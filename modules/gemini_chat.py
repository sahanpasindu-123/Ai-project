"""
Gemini Chat Module for Sri Lankan Science Chatbot
Uses Gemini API to understand questions and format answers from system data only
"""

import os
import re
import logging
from typing import Dict, List, Optional, Any

# Gemini API import
try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False

class GeminiChat:
    def __init__(self, knowledge_base, api_key: str = None):
        """Initialize Gemini Chat with knowledge base and API key"""
        self.kb = knowledge_base
        self.api_key = api_key or os.environ.get('GEMINI_API_KEY', '')
        self.model = None
        self.setup_logging()
        
        if GEMINI_AVAILABLE and self.api_key:
            self._initialize_gemini()
        else:
            self.logger.warning("Gemini API not available. Using basic search mode.")
    
    def setup_logging(self):
        """Setup logging configuration"""
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
    
    def _initialize_gemini(self):
        """Initialize Gemini model"""
        try:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel('gemini-pro')
            self.logger.info("Gemini API initialized successfully")
        except Exception as e:
            self.logger.error(f"Failed to initialize Gemini: {str(e)}")
            self.model = None
    
    def set_api_key(self, api_key: str):
        """Set or update the API key"""
        self.api_key = api_key
        if GEMINI_AVAILABLE and api_key:
            self._initialize_gemini()
    
    def extract_keywords(self, question: str) -> List[str]:
        """Extract key concepts from user question using Gemini or basic method"""
        # Basic keyword extraction (works without API)
        stop_words = {'what', 'is', 'the', 'a', 'an', 'how', 'why', 'when', 'where', 
                      'which', 'who', 'are', 'was', 'were', 'be', 'been', 'being',
                      'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would',
                      'could', 'should', 'may', 'might', 'must', 'can', 'of', 'in',
                      'to', 'for', 'with', 'on', 'at', 'by', 'from', 'about', 'tell',
                      'me', 'explain', 'describe', 'define', 'give', 'please', 'i', 'want'}
        
        words = re.findall(r'\b[a-zA-Z]{3,}\b', question.lower())
        keywords = [w for w in words if w not in stop_words]
        
        return keywords
    
    def search_system_data(self, question: str, grade: str = None) -> Dict[str, Any]:
        """Search lessons and short notes for relevant content"""
        keywords = self.extract_keywords(question)
        self.logger.info(f"Searching for keywords: {keywords}")
        
        results = {
            'found': False,
            'content': [],
            'source': [],
            'grade': grade
        }
        
        # Search in knowledge base
        search_results = self.kb.search_by_keyword(' '.join(keywords), grade, limit=5)
        
        if search_results:
            results['found'] = True
            for result in search_results:
                file_data = result.get('file_data', {})
                grade_found = result.get('grade', '')
                lesson = file_data.get('metadata', {}).get('lesson', '')
                
                # Get relevant topics
                topics = file_data.get('topics', [])
                relevant_content = []
                
                for topic in topics:
                    topic_title = topic.get('title', '')
                    topic_content = topic.get('content', '')
                    
                    # Check if topic is relevant to keywords
                    if any(kw in topic_title.lower() or kw in topic_content.lower() for kw in keywords):
                        relevant_content.append({
                            'topic': topic_title,
                            'content': topic_content[:1500]  # Limit content length
                        })
                
                if relevant_content:
                    results['content'].extend(relevant_content)
                    results['source'].append(f"{grade_found} - {lesson}")
        
        # Also search in lesson files directly if not enough content
        if not results['content'] or len(results['content']) < 2:
            file_results = self._search_lesson_files(keywords, grade)
            if file_results:
                results['found'] = True
                results['content'].extend(file_results['content'])
                results['source'].extend(file_results['source'])
        
        return results
    
    def _search_lesson_files(self, keywords: List[str], grade: str = None) -> Dict[str, Any]:
        """Search directly in lesson files"""
        results = {'content': [], 'source': []}
        
        base_path = 'data_input_processed'
        
        # Determine which grades to search
        if grade:
            grades_to_search = [grade]
        else:
            grades_to_search = [f'Grade {i}' for i in range(6, 12)]
        
        for g in grades_to_search:
            # Search in lessons folder
            lessons_path = os.path.join(base_path, g, 'lessons')
            if os.path.exists(lessons_path):
                for filename in os.listdir(lessons_path):
                    if filename.endswith('.txt'):
                        file_path = os.path.join(lessons_path, filename)
                        try:
                            with open(file_path, 'r', encoding='utf-8') as f:
                                content = f.read()
                            
                            # Check if content matches keywords
                            if any(kw in content.lower() for kw in keywords):
                                # Extract relevant paragraphs
                                paragraphs = content.split('\n\n')
                                for para in paragraphs:
                                    if any(kw in para.lower() for kw in keywords) and len(para) > 50:
                                        results['content'].append({
                                            'topic': filename.replace('.txt', ''),
                                            'content': para[:1000]
                                        })
                                        results['source'].append(f"{g} - {filename.replace('.txt', '')}")
                                        break
                        except Exception as e:
                            self.logger.error(f"Error reading {file_path}: {str(e)}")
            
            # Search in short notes folder
            notes_path = os.path.join(base_path, g, 'short notes')
            if os.path.exists(notes_path):
                for filename in os.listdir(notes_path):
                    if filename.endswith('.txt'):
                        file_path = os.path.join(notes_path, filename)
                        try:
                            with open(file_path, 'r', encoding='utf-8') as f:
                                content = f.read()
                            
                            if any(kw in content.lower() for kw in keywords):
                                results['content'].append({
                                    'topic': filename.replace(' - Short Notes.txt', ''),
                                    'content': content[:1500]
                                })
                                results['source'].append(f"{g} - {filename.replace('.txt', '')} (Short Notes)")
                                break
                        except Exception as e:
                            self.logger.error(f"Error reading {file_path}: {str(e)}")
        
        return results
    
    def generate_answer(self, question: str, system_content: Dict[str, Any]) -> str:
        """Generate answer using Gemini based on system data only"""
        
        if not system_content.get('found') or not system_content.get('content'):
            return self._no_data_response(question)
        
        # Prepare context from system data
        context = self._prepare_context(system_content)
        sources = list(set(system_content.get('source', [])))[:3]
        
        if self.model:
            try:
                # Use Gemini to format the answer
                prompt = f"""You are a science tutor for Sri Lankan students. Answer the following question using ONLY the information provided below. Do not add any information not in the context.

CONTEXT FROM TEXTBOOKS:
{context}

STUDENT QUESTION: {question}

INSTRUCTIONS:
1. Answer only using information from the context above
2. Keep the answer clear and educational for students
3. If the context doesn't contain enough information, say so
4. Use simple language appropriate for school students
5. Do not make up any information

ANSWER:"""

                response = self.model.generate_content(prompt)
                answer = response.text
                
                # Add source attribution
                if sources:
                    answer += f"\n\n📚 **Source:** {', '.join(sources[:3])}"
                
                return answer
                
            except Exception as e:
                self.logger.error(f"Gemini API error: {str(e)}")
                return self._format_basic_answer(question, system_content)
        else:
            return self._format_basic_answer(question, system_content)
    
    def _prepare_context(self, system_content: Dict[str, Any]) -> str:
        """Prepare context from system content"""
        context_parts = []
        for item in system_content.get('content', [])[:5]:
            topic = item.get('topic', 'Unknown Topic')
            content = item.get('content', '')
            context_parts.append(f"**{topic}:**\n{content}")
        
        return "\n\n".join(context_parts)
    
    def _format_basic_answer(self, question: str, system_content: Dict[str, Any]) -> str:
        """Format answer without Gemini (basic mode)"""
        answer_parts = ["Based on your textbook materials:\n"]
        
        for item in system_content.get('content', [])[:3]:
            topic = item.get('topic', '')
            content = item.get('content', '')
            
            if topic:
                answer_parts.append(f"📖 **{topic}:**")
            answer_parts.append(content[:800])
            answer_parts.append("")
        
        sources = list(set(system_content.get('source', [])))[:3]
        if sources:
            answer_parts.append(f"\n📚 **Source:** {', '.join(sources)}")
        
        return "\n".join(answer_parts)
    
    def _no_data_response(self, question: str) -> str:
        """Response when no relevant data found"""
        return f"""I couldn't find information about "{question}" in your textbook materials.

This topic might be:
- Outside your current syllabus
- Covered in a different grade level
- Phrased differently in your textbooks

💡 **Suggestions:**
1. Try rephrasing your question
2. Check if you've selected the correct grade
3. Ask about specific topics from your lessons

Would you like me to help with another science topic?"""
    
    def chat(self, question: str, grade: str = None) -> Dict[str, Any]:
        """Main chat function - process question and return answer"""
        self.logger.info(f"Processing question: {question} (Grade: {grade})")
        
        # Search for relevant content in system data
        search_results = self.search_system_data(question, grade)
        
        # Generate answer based on found content
        answer = self.generate_answer(question, search_results)
        
        return {
            'success': True,
            'answer': answer,
            'found_in_system': search_results.get('found', False),
            'sources': list(set(search_results.get('source', [])))[:3],
            'grade': grade
        }