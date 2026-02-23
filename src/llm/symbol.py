# from openai import OpenAI
import dotenv
import os
import requests
from ..utils.logger import logger

dotenv.load_dotenv()

# Sneos Chat Completion API (replaces Groq for add_symbol / optimize_result)
SNOS_API_URL = os.getenv(
    "SNOS_API_URL",
    "https://func-api-g65xq7n52soq6.azurewebsites.net/api/CallAPIs",
)
SNOS_API_CODE = os.getenv(
    "SNOS_API_CODE",
    "ihf83gR_YYWamfcX-YsUvBTqSxmsl4Tog5RYeUXU9VfWAzFugbFGiQ%3D%3D",
)
SNOS_API_SOURCE = os.getenv("SNOS_API_SOURCE", "anthropic")

SNOS_HEADERS = {
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "Origin": "https://sneos.com",
    "Pragma": "no-cache",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "cross-site",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Content-Type": "application/json; charset=utf-8",
    "sec-ch-ua": '"Chromium";v="140", "Not=A?Brand";v="24", "Google Chrome";v="140"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"macOS"',
}


def _call_sneos(prompt: str, max_tokens: int | None = None) -> tuple[str | None, Exception | None]:
    """Call Sneos Chat Completion API. Returns (text, error)."""
    if not prompt:
        return None, ValueError("Prompt is required")
    body = {"ApiSource": SNOS_API_SOURCE, "Prompt": prompt}
    if max_tokens is not None:
        body["MaxTokens"] = max_tokens
    url = f"{SNOS_API_URL}?code={SNOS_API_CODE}"
    try:
        r = requests.post(url, json=body, headers=SNOS_HEADERS, timeout=60)
        r.raise_for_status()
        data = r.json() if r.text else {}
    except requests.RequestException as e:
        logger.error("Sneos API request error: %s", e)
        return None, e
    except ValueError as e:
        logger.error("Sneos API JSON error: %s", e)
        return None, e

    if isinstance(data, str):
        return data, None
    if data.get("text"):
        return str(data["text"]).strip(), None
    if data.get("response"):
        return str(data["response"]).strip(), None
    if data.get("content"):
        return str(data["content"]).strip(), None
    if data.get("message"):
        return str(data["message"]).strip(), None
    return str(data).strip(), None


class SymbolProcessor:
    def __init__(self):
        # Commented out: Groq/OpenAI (replaced by Sneos)
        # self.client = OpenAI(api_key=os.getenv("GROQ_API_KEY"), base_url=os.getenv("GROQ_BASE_URL"))
        # self.model = os.getenv("GROQ_ADD_SYMBOL_MODEL", "llama3-8b-8192")
        pass

    def add_symbol(self, text):
        """为输入的文本添加合适的标点符号"""

        system_prompt = """
        Please add appropriate punctuation to the user's input and return it. Apart from this, do not add or modify anything else. Do not translate the user's input. Do not add any explanation. Do not answer the user's question and so on. Just output the user's input with punctuation!
        """
        prompt = system_prompt.strip() + "\n\nUser input:\n" + text
        try:
            logger.info("Adding punctuation symbols...")
            # Commented out: Groq chat completion
            # response = self.client.chat.completions.create(
            #     model=self.model,
            #     messages=[
            #     {"role": "system", "content": system_prompt},
            #     {"role": "user", "content": text}
            # ]
            # )
            # return response.choices[0].message.content
            result, err = _call_sneos(prompt)
            if err:
                return text
            return result or text
        except Exception as e:
            return text

    def optimize_result(self, text):
        """优化识别结果"""
        # system_prompt = """
        # You are a content input optimizer.
        # ...
        # """

        system_prompt = """
        You are a speech recognition content input optimizer.
        Please optimize the user's input based on your knowledge.
        And add appropriate punctuation to the user's input.
        Do not change the user's language.
        Do not add any explanation.
        Do not add answer to the user's question,just output the optimized content.
        """
        prompt = system_prompt.strip() + "\n\nUser input:\n" + text
        try:
            logger.info("正在优化识别结果...")
            # Commented out: Groq chat completion
            # response = self.client.chat.completions.create(
            #     model=self.model,
            #     messages=[
            #     {"role": "system", "content": system_prompt},
            #     {"role": "user", "content": text}
            # ]
            # )
            # return response.choices[0].message.content
            result, err = _call_sneos(prompt)
            if err:
                return text
            return result or text
        except Exception as e:
            return text
