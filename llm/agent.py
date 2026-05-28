import os
import logging
import json
from typing import Tuple, Dict, Any, List
from llm.prompts import SYSTEM_PROMPT

logger = logging.getLogger(__name__)

class LLMAgent:
    """Intelligent reasoning layer executing Chain-of-Thought planning using LLM models or a local fallback simulator."""
    
    def __init__(self):
        self.api_key_gemini = os.getenv("GEMINI_API_KEY")
        self.api_key_openai = os.getenv("OPENAI_API_KEY")

    def generate_decision(self, context_doc: str) -> str:
        """
        Sends the context to the LLM and returns the raw response text.
        If no API keys are available, runs fallback mock responses to simulate reasoning.
        """
        if self.api_key_gemini:
            logger.info("Generating decision using Gemini model...")
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.api_key_gemini)
                model = genai.GenerativeModel(
                    model_name="gemini-1.5-flash",
                    system_instruction=SYSTEM_PROMPT
                )
                response = model.generate_content(context_doc)
                return response.text
            except Exception as e:
                logger.error(f"Gemini API execution failed: {e}. Falling back to simulation.", exc_info=True)
                
        elif self.api_key_openai:
            logger.info("Generating decision using OpenAI model...")
            try:
                from openai import OpenAI
                client = OpenAI(api_key=self.api_key_openai)
                response = client.chat.completions.create(
                    model="gpt-3.5-turbo",
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": context_doc}
                    ],
                    temperature=0.1
                )
                return response.choices[0].message.content
            except Exception as e:
                logger.error(f"OpenAI API execution failed: {e}. Falling back to simulation.", exc_info=True)
        
        # Simulation fallback
        logger.warning("No active LLM API keys found. Running locally simulated agent reasoning...")
        return self._simulate_llm_response(context_doc)

    def parse_response(self, raw_response: str) -> Tuple[str, List[Dict[str, Any]]]:
        """
        Parses raw LLM text to extract reasoning Chain-of-Thought (CoT) and proposed tools/trades.
        
        Returns:
            Tuple[str, List[Dict[str, Any]]]: (reasoning_cot, list of proposed trade dictionaries)
        """
        reasoning_lines = []
        tool_calls = []
        
        lines = raw_response.splitlines()
        capturing_tools = False
        tool_json_str = ""
        
        for line in lines:
            if line.startswith("TOOL CALLS:"):
                capturing_tools = True
                # Check if there is JSON on the same line
                content = line.split("TOOL CALLS:", 1)[1].strip()
                if content:
                    tool_json_str += content
                continue
            
            if capturing_tools:
                tool_json_str += line + "\n"
            else:
                reasoning_lines.append(line)
                
        # Parse JSON block
        if tool_json_str:
            try:
                # Strip markdown code fence syntax if the LLM wrapped JSON in it
                cleaned_json = tool_json_str.strip()
                if cleaned_json.startswith("```"):
                    # remove ```json and ```
                    lines_json = cleaned_json.splitlines()
                    if lines_json[0].startswith("```"):
                        lines_json = lines_json[1:]
                    if lines_json and lines_json[-1].startswith("```"):
                        lines_json = lines_json[:-1]
                    cleaned_json = "\n".join(lines_json)
                
                parsed = json.loads(cleaned_json)
                if isinstance(parsed, list):
                    tool_calls = parsed
                elif isinstance(parsed, dict):
                    tool_calls = [parsed]
            except Exception as ex:
                logger.error(f"Failed to parse proposed action JSON: '{tool_json_str}'. Error: {ex}")
                tool_calls = []
                
        reasoning_cot = "\n".join(reasoning_lines).strip()
        return reasoning_cot, tool_calls

    def _simulate_llm_response(self, context_doc: str) -> str:
        """Helper to generate structurally compliant simulated agent decisions for testing."""
        # Simple heuristic simulation based on triggers inside the context document
        if "Drop" in context_doc or "Oversold" in context_doc:
            return (
                "ANALYSIS:\n"
                "The sensing triggers indicate a drop in the BTC/USDT price or oversold RSI levels.\n"
                "This indicates short-term downward exhaustion.\n\n"
                "HYPOTHESIS:\n"
                "BTC price is likely to find support at the current levels and rebound.\n\n"
                "CONFIDENCE:\n"
                "MEDIUM\n\n"
                "ACTION PLAN:\n"
                "Propose a small buying position and configure an additional RSI target trigger.\n\n"
                "TOOL CALLS:\n"
                "[\n"
                "  {\n"
                "    \"action\": \"buy\",\n"
                "    \"symbol\": \"BTC/USDT\",\n"
                "    \"amount\": 0.005,\n"
                "    \"price\": 58000.0\n"
                "  },\n"
                "  {\n"
                "    \"action\": \"propose_trigger\",\n"
                "    \"name\": \"BTC RSI Oversold 25\",\n"
                "    \"condition_type\": \"rsi_below\",\n"
                "    \"parameters\": {\"symbol\": \"BTC/USDT\", \"threshold\": 25.0}\n"
                "  }\n"
                "]"
            )
        else:
            return (
                "ANALYSIS:\n"
                "Markets appear stable. No triggers have fired.\n\n"
                "HYPOTHESIS:\n"
                "Sideway consolidation expected.\n\n"
                "CONFIDENCE:\n"
                "HIGH\n\n"
                "ACTION PLAN:\n"
                "No action needed. Maintain current exposure and preserve capital.\n\n"
                "TOOL CALLS:\n"
                "[]"
            )
