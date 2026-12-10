import json
from typing import Any, Dict, List

import httpx

from app.config import settings
from app.providers.base import (
    ProviderConfigurationError,
    ProviderExecutionError,
    TranslationProvider,
)


class OpenAITranslationProvider(TranslationProvider):
    name = "openai"

    async def translate_segments(
        self,
        segments: List[Dict[str, Any]],
        source_language: str,
        target_language: str,
    ) -> List[str]:
        if not settings.OPENAI_API_KEY:
            raise ProviderConfigurationError(
                "OPENAI_API_KEY is not configured on the server for OpenAI translation."
            )
        if not segments:
            return []

        url = f"{settings.OPENAI_BASE_URL.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
            "Content-Type": "application/json",
        }
        numbered = [
            {"index": i, "speaker": s.get("speaker_id", "SPEAKER_00"), "text": s["original_text"]}
            for i, s in enumerate(segments)
        ]
        system_prompt = (
            "You are an expert audiovisual dubbing translator. Translate dialogue segments "
            f"from '{source_language}' into '{target_language}'. Preserve original meaning, "
            "conversational register, speaker tone, and concise spoken pacing suitable for dubbing. "
            "Return valid JSON strictly matching: {\"translations\": [{\"index\": 0, \"text\": \"...\"}]}."
        )
        body = {
            "model": settings.OPENAI_TRANSLATION_MODEL,
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps({"segments": numbered}, ensure_ascii=False)},
            ],
        }
        async with httpx.AsyncClient(timeout=180.0) as client:
            resp = await client.post(url, headers=headers, json=body)
        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"OpenAI Translation failed ({resp.status_code}): {resp.text[:400]}"
            )
        content = resp.json()["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        items = parsed.get("translations", [])
        by_idx = {int(item["index"]): str(item["text"]).strip() for item in items if "index" in item}
        if len(by_idx) != len(segments):
            raise ProviderExecutionError(
                f"Translation count mismatch: expected {len(segments)}, got {len(by_idx)}"
            )
        return [by_idx[i] for i in range(len(segments))]


class DeepLTranslationProvider(TranslationProvider):
    name = "deepl"

    async def translate_segments(
        self,
        segments: List[Dict[str, Any]],
        source_language: str,
        target_language: str,
    ) -> List[str]:
        if not settings.DEEPL_API_KEY:
            raise ProviderConfigurationError(
                "DEEPL_API_KEY is not configured on the server for DeepL translation."
            )
        if not segments:
            return []

        endpoint = (
            "https://api-free.deepl.com/v2/translate"
            if settings.DEEPL_API_KEY.endswith(":fx")
            else "https://api.deepl.com/v2/translate"
        )
        lang_map = {"en": "EN-US", "zh": "ZH", "pt": "PT-BR", "fil": "TL"}
        target_code = lang_map.get(target_language.lower(), target_language.upper())
        payload: Dict[str, Any] = {
            "text": [s["original_text"] for s in segments],
            "target_lang": target_code,
        }
        if source_language and source_language != "auto":
            payload["source_lang"] = source_language.upper()[:2]

        headers = {
            "Authorization": f"DeepL-Auth-Key {settings.DEEPL_API_KEY}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(endpoint, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"DeepL Translation failed ({resp.status_code}): {resp.text[:400]}"
            )
        return [t["text"].strip() for t in resp.json().get("translations", [])]


class GoogleTranslateProvider(TranslationProvider):
    name = "google_translate"

    async def translate_segments(
        self,
        segments: List[Dict[str, Any]],
        source_language: str,
        target_language: str,
    ) -> List[str]:
        if not settings.GOOGLE_TRANSLATE_API_KEY:
            raise ProviderConfigurationError(
                "GOOGLE_TRANSLATE_API_KEY is not configured on the server for Google Translate."
            )
        if not segments:
            return []

        target = "tl" if target_language.lower() == "fil" else target_language
        params = {"key": settings.GOOGLE_TRANSLATE_API_KEY}
        payload: Dict[str, Any] = {
            "q": [s["original_text"] for s in segments],
            "target": target,
            "format": "text",
        }
        if source_language and source_language != "auto":
            payload["source"] = source_language

        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                "https://translation.googleapis.com/language/translate/v2",
                params=params,
                json=payload,
            )
        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"Google Translate failed ({resp.status_code}): {resp.text[:400]}"
            )
        translations = resp.json()["data"]["translations"]
        return [t["translatedText"].strip() for t in translations]
