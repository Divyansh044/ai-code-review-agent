from openai import AsyncOpenAI

from app.llm.prompts import build_messages
from app.models import ReviewContext, ReviewResult


class LLMReviewer:
    def __init__(self, api_key: str, model: str, client: AsyncOpenAI | None = None) -> None:
        self._client = client or AsyncOpenAI(api_key=api_key)
        self._model = model

    async def generate_review(self, context: ReviewContext) -> ReviewResult:
        messages = build_messages(context)

        completion = await self._client.chat.completions.parse(
            model=self._model,
            messages=messages,
            response_format=ReviewResult,
        )

        message = completion.choices[0].message
        if message.parsed is None:
            raise ValueError(f"LLM refused to produce a review: {message.refusal}")
        return message.parsed
