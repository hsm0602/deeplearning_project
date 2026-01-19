from __future__ import annotations
from dataclasses import dataclass
import requests
from typing import Optional, Dict, Any


@dataclass
class OllamaConfig:
    base_url: str
    model: str


class OllamaClient:
    def __init__(self, cfg: OllamaConfig):
        self.cfg = cfg

    def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        temperature: float = 0.2,
        top_p: float = 0.9,
        num_predict: int = 700,
        stop: Optional[list[str]] = None,
    ) -> str:
        """
        Ollama /api/generate 호출 (stream=False로 단순화)
        """
        url = f"{self.cfg.base_url.rstrip('/')}/api/generate"
        payload: Dict[str, Any] = {
            "model": self.cfg.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature,
                "top_p": top_p,
                "num_predict": num_predict,
            },
        }
        if system:
            payload["system"] = system
        if stop:
            payload["options"]["stop"] = stop

        r = requests.post(url, json=payload, timeout=120)
        r.raise_for_status()
        data = r.json()
        return data.get("response", "")
