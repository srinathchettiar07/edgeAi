"""
Local LLM inference service using llama-cpp-python.

Loads a quantized GGUF model (Qwen2.5-1.5B) and provides
synchronous and streaming generation interfaces.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Generator

from llama_cpp import Llama


@dataclass
class LLMConfig:
    """Inference configuration for the local model."""

    model_path: str = os.path.join("models", "qwen2.5-1.5b-instruct-q4_k_m.gguf")
    n_ctx: int = 2048
    n_threads: int = 4
    n_gpu_layers: int = 0
    n_batch: int = 512
    max_tokens: int = 512
    temperature: float = 0.7
    top_p: float = 0.9
    top_k: int = 40
    repeat_penalty: float = 1.1
    stop: list[str] = field(default_factory=lambda: ["<|im_end|>", "<|endoftext|>"])
    verbose: bool = False


def _build_prompt(system: str, user: str, history: str = "", retrieved: str = "") -> str:
    """Format a prompt using the Qwen2.5 ChatML template."""
    prompt = f"<|im_start|>system\n{system}<|im_end|>\n"
    if retrieved:
        prompt += f"<|im_start|>system\nRelevant past messages:\n{retrieved}<|im_end|>\n"
    if history:
        prompt += history
    prompt += f"<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n"
    return prompt


def build_history_block(messages: list[dict]) -> str:
    """Convert a list of {role, content} dicts into ChatML turns."""
    block = ""
    for msg in messages:
        role = msg["role"]
        content = msg["content"]
        block += f"<|im_start|>{role}\n{content}<|im_end|>\n"
    return block


class LLMService:
    """Manages model lifecycle and exposes generation methods."""

    def __init__(self, config: LLMConfig | None = None, model_path: str | None = None):
        self._config = config or LLMConfig()
        if model_path:
            self._config.model_path = model_path
        self._model: Llama | None = None

    def load(self) -> None:
        if self._model is not None:
            return
        self._model = Llama(
            model_path=self._config.model_path,
            n_ctx=self._config.n_ctx,
            n_threads=self._config.n_threads,
            n_gpu_layers=self._config.n_gpu_layers,
            n_batch=self._config.n_batch,
            verbose=self._config.verbose,
        )

    def unload(self) -> None:
        self._model = None

    @property
    def model(self) -> Llama:
        if self._model is None:
            self.load()
        return self._model

    def count_tokens(self, text: str) -> int:
        return len(self.model.tokenize(text.encode("utf-8")))

    def generate_raw(self, prompt: str, *, max_tokens: int | None = None, temperature: float | None = None) -> str:
        """Run inference on an already-formatted prompt string."""
        output = self.model(
            prompt,
            max_tokens=max_tokens or self._config.max_tokens,
            temperature=temperature or self._config.temperature,
            top_p=self._config.top_p,
            top_k=self._config.top_k,
            repeat_penalty=self._config.repeat_penalty,
            stop=self._config.stop,
            echo=False,
        )
        return output["choices"][0]["text"].strip()

    def stream_raw(self, prompt: str, *, max_tokens: int | None = None, temperature: float | None = None):
        """Stream tokens from an already-formatted prompt string."""
        stream = self.model(
            prompt,
            max_tokens=max_tokens or self._config.max_tokens,
            temperature=temperature or self._config.temperature,
            top_p=self._config.top_p,
            top_k=self._config.top_k,
            repeat_penalty=self._config.repeat_penalty,
            stop=self._config.stop,
            echo=False,
            stream=True,
        )
        for chunk in stream:
            token = chunk["choices"][0]["text"]
            if token:
                yield token

    def generate(
        self,
        prompt: str,
        system: str = "You are a helpful AI assistant.",
        *,
        history: str = "",
        retrieved: str = "",
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> str:
        formatted = _build_prompt(system, prompt, history, retrieved)
        output = self.model(
            formatted,
            max_tokens=max_tokens or self._config.max_tokens,
            temperature=temperature or self._config.temperature,
            top_p=self._config.top_p,
            top_k=self._config.top_k,
            repeat_penalty=self._config.repeat_penalty,
            stop=self._config.stop,
            echo=False,
        )
        return output["choices"][0]["text"].strip()

    def stream(
        self,
        prompt: str,
        system: str = "You are a helpful AI assistant.",
        *,
        history: str = "",
        retrieved: str = "",
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> Generator[str, None, None]:
        formatted = _build_prompt(system, prompt, history, retrieved)
        stream = self.model(
            formatted,
            max_tokens=max_tokens or self._config.max_tokens,
            temperature=temperature or self._config.temperature,
            top_p=self._config.top_p,
            top_k=self._config.top_k,
            repeat_penalty=self._config.repeat_penalty,
            stop=self._config.stop,
            echo=False,
            stream=True,
        )
        for chunk in stream:
            token = chunk["choices"][0]["text"]
            if token:
                yield token


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Local LLM inference")
    parser.add_argument("--model", default=LLMConfig.model_path, help="GGUF model path")
    parser.add_argument("--prompt", default="What is edge AI?")
    parser.add_argument("--stream", action="store_true")
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--gpu-layers", type=int, default=0)
    args = parser.parse_args()

    config = LLMConfig(
        model_path=args.model,
        n_threads=args.threads,
        n_gpu_layers=args.gpu_layers,
        max_tokens=args.max_tokens,
    )
    service = LLMService(config=config)
    print(f"Loading model: {config.model_path}")
    service.load()
    print("Model loaded.\n")

    if args.stream:
        print("Assistant: ", end="", flush=True)
        for token in service.stream(args.prompt):
            print(token, end="", flush=True)
        print()
    else:
        response = service.generate(args.prompt)
        print(f"Assistant: {response}")
