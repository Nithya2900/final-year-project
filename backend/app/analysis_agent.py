import os
import json
import logging
import google.generativeai as genai

logger = logging.getLogger(__name__)

class PatentAnalysisAgent:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            logger.warning("GEMINI_API_KEY environment variable is not set. Gemini calls will fail.")
        else:
            genai.configure(api_key=api_key)
        
        # Model defaults to gemini-1.5-flash but can be configured to gemini-2.5-flash or gemini-2.0-flash
        self.model_name = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

    def analyze_novelty(self, title: str, description: str, similar_patents: list[dict]) -> dict:
        """
        title: Title of the invention
        description: Description of the invention
        similar_patents: List of dicts containing patent metadata and similarity score
        """
        if not os.getenv("GEMINI_API_KEY"):
            # Return a mock response if API Key is not set, so the app remains functional for testing
            return self._generate_mock_analysis(title, similar_patents)

        patents_context = ""
        for i, p in enumerate(similar_patents):
            patents_context += f"""
--- PRIOR ART PATENT {i+1} ---
Patent ID: {p.get('patent_id')}
Title: {p.get('title')}
Abstract: {p.get('abstract')}
Claims: {p.get('claims', 'N/A')}
Classification: {p.get('classification', 'N/A')}
Similarity Score: {p.get('similarity_score', 0.0):.4f}
"""

        prompt = f"""
You are a professional patent examiner and IP analyst. Analyze the following proposed invention for novelty and non-obviousness against the provided prior art patents.

PROPOSED INVENTION:
Title: {title}
Description: {description}

PRIOR ART DATABASE SEARCH RESULTS (TOP SIMILAR PATENTS):
{patents_context}

Perform a detailed, structured novelty assessment.
You must return your response in JSON format. The JSON object must strictly match the following schema:
{{
  "novelty_score": <int: score between 0 and 100 where 100 means fully novel and 0 means identical to prior art>,
  "similar_patents_analysis": [
    {{
      "patent_id": "<string>",
      "title": "<string>",
      "similarities": "<string: detailed description of overlapping concepts/methods/claims>",
      "differences": "<string: detailed description of differentiating factors/features>",
      "relevance_level": "<string: 'High' | 'Medium' | 'Low'>"
    }}
  ],
  "key_findings": "<string: brief summary of overall originality and findings>",
  "recommendations": [
    "<string: recommendation 1 (e.g. how to narrow claims, focus on X, search Y)>",
    "<string: recommendation 2>"
  ]
}}
"""

        try:
            model = genai.GenerativeModel(self.model_name)
            response = model.generate_content(
                prompt,
                generation_config={"response_mime_type": "application/json"}
            )
            # Parse the JSON response
            result = json.loads(response.text)
            return result
        except Exception as e:
            logger.error(f"Error calling Gemini API: {e}")
            # Fallback to mock analysis if API call errors out
            return self._generate_mock_analysis(title, similar_patents, error=str(e))

    def _generate_mock_analysis(self, title: str, similar_patents: list[dict], error: str = None) -> dict:
        # Mock analysis generation for offline testing or missing API keys
        logger.info("Generating mock analysis report.")
        
        # Calculate a simple score based on similarity scores
        avg_sim = 0.0
        if similar_patents:
            avg_sim = sum(p.get('similarity_score', 0.0) for p in similar_patents) / len(similar_patents)
        
        # Invert average similarity to get novelty score (0-100)
        score = int(max(10, min(95, (1.0 - avg_sim) * 100)))
        
        sim_analysis = []
        for p in similar_patents:
            sim_analysis.append({
                "patent_id": p.get('patent_id', 'US9999999B2'),
                "title": p.get('title', 'Unknown Patent'),
                "similarities": "Contains related terminology and similar high-level objectives in the field.",
                "differences": "The user's invention introduces custom integration mechanisms that are not explicitly detailed here.",
                "relevance_level": "High" if p.get('similarity_score', 0.0) > 0.7 else "Medium" if p.get('similarity_score', 0.0) > 0.5 else "Low"
            })
            
        return {
            "novelty_score": score,
            "similar_patents_analysis": sim_analysis,
            "key_findings": f"Mock analysis for '{title}'. " + (f"API call failed: {error}" if error else "Gemini API key is not set. Please set GEMINI_API_KEY in .env for actual AI analysis."),
            "recommendations": [
                "Verify specific claim language against the identified patents.",
                "Consider refining the description to emphasize the novel architecture.",
                "Set GEMINI_API_KEY in the backend .env file to enable live analysis."
            ]
        }
