import ollama
from typing import AsyncGenerator, Dict, List, Tuple
from rich import print as rich_print

from config_manager import MAX_THINKING_CHARS, MAX_TRANSACTION_TOKENS, MAX_SESSION_TOKENS


class OllamaClientError(RuntimeError):
    """Base exception for OllamaClient errors."""


class OllamaNetworkError(OllamaClientError):
    """Raised when there is a connection or network-related issue."""


class OllamaModelError(OllamaClientError):
    """Raised when the model itself returns an error or is unavailable."""


class OllamaTimeoutError(OllamaClientError):
    """Raised when the request times out."""


class OllamaClient:
    """Handles real-time streaming communication with Ollama utilizing AsyncIO."""


    @staticmethod
    async def chat_stream(model: str, messages: List[Dict], is_thinking_allowed: bool) -> AsyncGenerator[Tuple[str, bool], None]:
        """
        Sends a message to the specified Ollama model and streams the response back,
        strictly enforcing a valid JSON output structure. If thinking exceeds
        MAX_THINKING_CHARS before content starts, aborts thinking and retries with think=False.
        """
        try:
            # Initialize the asynchronous client
            async_client = ollama.AsyncClient()
            # Initiate a streaming chat request
            options = {
                "temperature": 0.2,       # Lower temperature lowers syntax variance and lowers second-guessing
                "top_p": 0.9,
                "repeat_penalty": 1.08,
                "repeat_last_n": 256,
                "num_ctx": MAX_SESSION_TOKENS,  
                "num_predict": MAX_TRANSACTION_TOKENS,
            }

            info = await async_client.show(model=model)
            can_model_think = "thinking" in info.get("capabilities", [])
            should_think = is_thinking_allowed and can_model_think

            response = await async_client.chat(
                model=model,
                messages=messages,
                stream=True,
                options=options,
                format="json",
                think=should_think,
            )

            thinking_chars = 0
            thinking_capped = False
            content_started = False

            async for chunk in response:
                if not hasattr(chunk, "message"):
                    continue

                # 1. Track and yield thinking tokens up to MAX_THINKING_CHARS
                thinking = getattr(chunk.message, "thinking", None)
                if thinking:
                    remaining = MAX_THINKING_CHARS - thinking_chars
                    if remaining > 0:
                        allowed_slice = thinking[:remaining]
                        thinking_chars += len(allowed_slice)
                        yield allowed_slice, True

                    # If we hit the cap before the JSON response started, abort and fall back
                    if thinking_chars >= MAX_THINKING_CHARS and not content_started:
                        thinking_capped = True
                        await response.aclose()
                        break

                # 2. Yield actual JSON response content
                if chunk.message.content:
                    content_started = True
                    yield chunk.message.content, False

            # Retry a thinking-only or empty stream once without thinking enabled.
            if not content_started:
                reason = (
                    f"exceeded {MAX_THINKING_CHARS} thinking characters"
                    if thinking_capped
                    else "ended without response content"
                )
                rich_print(
                    f"[yellow]Model {model} {reason}; retrying once with "
                    "thinking disabled.[/yellow]"
                )
    
                fallback_response = await async_client.chat(
                    model=model,
                    messages=messages,
                    stream=True,
                    options=options,
                    format="json",
                    think=False,
                )
                fallback_content_started = False
                async for chunk in fallback_response:
                    if hasattr(chunk, "message") and chunk.message.content:
                        fallback_content_started = True
                        yield chunk.message.content, False
                if not fallback_content_started:
                    rich_print(
                        f"[yellow]Model {model} returned no response content "
                        "after the retry.[/yellow]"
                    )

        except (ConnectionError, TimeoutError) as error:
            rich_print(f"[red]Network/Timeout error during Ollama chat: {error}[/red]")
            if isinstance(error, TimeoutError):
                raise OllamaTimeoutError(f"Ollama request timed out: {error}") from error
            raise OllamaNetworkError(f"Ollama network error: {error}") from error
        except ollama.ResponseError as error:
            rich_print(f"[red]Ollama model error: {error}[/red]")
            raise OllamaModelError(f"Ollama model error ({model}): {error}") from error
        except Exception as error:
            rich_print(f"[red]Unexpected Ollama API Error[/red]")
            raise OllamaClientError(f"Ollama API request failed: {error}") from error

    @staticmethod
    def get_stats(model: str) -> Tuple[str, str]:
        """
        Retrieves metadata and configuration details for a specific model.
        
        Args:
            model: The name of the model to inspect.
            
        Returns:
            A tuple containing (parameters, context_window) or error strings.
        """
        try:
            # Fetch model information from the Ollama server
            response = ollama.show(model=model)
            # Handle different return formats from the library
            if isinstance(response, dict):
                params = response.get('parameters', 'N/A')
                context = response.get('context_window', 'N/A')
            else:
                # If response is an object, access attributes directly
                params = getattr(response, 'parameters', 'N/A')
                context = getattr(response, 'context_window', 'N/A')
            return params, context
        except Exception as e:
            rich_print(f"[red]Error retrieving stats for model {model}: {e}[/red]")
            raise OllamaClientError(f"Failed to retrieve stats for {model}: {e}") from e