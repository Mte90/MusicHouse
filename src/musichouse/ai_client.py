"""AI client for MusicHouse."""

import json
import random
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from musichouse import config
from musichouse import log_setup as logging
from musichouse.error_handling import (
    APIConnectionError,
    APIKeyError,
    APIParseError,
    APITimeoutError,
)

logger = logging.get_logger(__name__)


def _should_retry_error(exc: Exception) -> bool:
    """Return True if the exception warrants a retry."""
    if isinstance(exc, APITimeoutError):
        return True
    if isinstance(exc, APIConnectionError):
        # Retry only on 5xx or 429; never on 400/401/403
        msg = str(exc)
        for code in (500, 502, 503, 504, 429):
            if f"{code}" in msg:
                return True
        return False
    return False


class AIClient:
    """Client for OpenAI-compatible API."""

    DEFAULT_MAX_TOKENS = 2000

    def __init__(
        self, 
        endpoint: str | None = None, 
        model: str | None = None,
        api_key: str | None = None,
        max_tokens: int | None = None
    ):
        self.endpoint = endpoint or config.get_endpoint()
        self.model = model or config.get_model()
        self.api_key = api_key or config.get_api_key()
        self.max_tokens = max_tokens if max_tokens is not None else self.DEFAULT_MAX_TOKENS

    def infer_tags(self, filename: str) -> dict[str, str]:
        """Infer artist and title from filename using AI."""
        prompt = f'Analyze: "{filename}". Return JSON with artist and title.'
        result = self._call_api(prompt)
        if result is None:
            return {"artist": "Unknown", "title": "Unknown"}
        return result

    def get_similar_artists(self, artist: str) -> list[str]:
        """Get similar artists."""
        prompt = f'Find 5-10 artists like "{artist}". Return JSON array.'
        result = self._call_api(prompt)
        # result can be a list (from array response) or dict
        if isinstance(result, list):
            return result
        if result is None:
            return []
        return result.get("artists", [])

    def get_similar_artists_json(
        self, artist: str, genres: list[str] | None = None, extra_context: str | None = None
    ) -> list[dict]:
        """Get similar artists as structured JSON.
        
        Prompts the LLM for a strict JSON array of objects with "artist" and "reason" fields.
        
        Args:
            artist: Seed artist name.
            genres: Optional list of genres to include as context in the prompt.
            
        Returns:
            List of dicts with "artist" (str) and "reason" (str) keys.
            
        Raises:
            ValueError: If response is malformed or invalid shape.
            APIParseError: If JSON parsing fails.
            APIConnectionError: If API call fails.
        """
        if not self.api_key:
            raise APIKeyError(
                "No API key configured. Please set your API key in Settings."
            )
        
        # Build prompt with optional genre context
        genre_context = ""
        if genres:
            genre_context = f"\n\nThe artist's known genres are: {', '.join(genres)}. Use this to find more relevant similar artists."
        
        # T45: optional free-form guidance from the user's custom prompt
        custom_context = ""
        if extra_context and extra_context.strip():
            custom_context = f"\n\nThe user adds this guidance: {extra_context.strip()}"
        
        prompt = f'''Provide ~8 artists similar to "{artist}". Return STRICT JSON array only, no markdown or prose.
Each item: {{"artist": "<name>", "reason": "<one line explanation>"}}
Example: [{{"artist": "Artist A", "reason": "Similar style"}}, {{"artist": "Artist B", "reason": "Same genre"}}]{genre_context}{custom_context}'''
        
        result = self._call_api(prompt)
        
        # Validate response shape
        if not isinstance(result, list):
            raise TypeError(f"Expected list response, got {type(result).__name__}")
        
        validated: list[dict[str, str]] = []
        for i, item in enumerate(result):
            if not isinstance(item, dict):
                raise TypeError(f"Item {i} is not a dict, got {type(item).__name__}")
            if "artist" not in item:
                raise ValueError(f"Item {i} missing required 'artist' field")
            artist_val = item.get("artist")
            if not isinstance(artist_val, str) or not artist_val.strip():
                raise ValueError(f"Item {i} 'artist' must be non-empty string")
            reason = item.get("reason", "")
            if not isinstance(reason, str):
                raise TypeError(f"Item {i} 'reason' must be string if present")
            validated.append({"artist": artist_val.strip(), "reason": reason.strip()})
        
        return validated

    def get_artist_genres(self, artist: str) -> list[str]:
        """Get artist genres."""
        prompt = f'What genres is "{artist}"? Return JSON array.'
        result = self._call_api(prompt)
        # result can be a list (from array response) or dict
        if isinstance(result, list):
            return result
        if result is None:
            return []
        return result.get("genres", [])

    def _categorize_artists_prompt(self, artists: list[str]) -> str:
        """Build prompt for artist categorization.

        Args:
            artists: List of artist names to categorize.

        Returns:
            Prompt string for the LLM.
        """
        # Format artists as a numbered list for clarity
        artists_list = "\n".join(f"{i+1}. {artist}" for i, artist in enumerate(artists))
        return f"""Categorize these artists into 1-3 short lowercase English genre tags each.

Artists:
{artists_list}

Return STRICT JSON only: {{"<artist>": ["genre1", "genre2"], ...}}
Example: {{"The Beatles": ["rock", "pop"], "Daft Punk": ["electronic", "disco"]}}

Do not add extra text, explanations, or markdown code blocks."""

    def categorize_artists(self, artists: list[str]) -> dict[str, list[str]]:
        """Categorize a list of artists into genres using AI.

        Args:
            artists: List of artist names to categorize.

        Returns:
            Dict mapping artist name to list of 1-3 lowercase English genre tags.

        Raises:
            ValueError: If a chunk fails to parse after all retries.
            APIConnectionError: If API call fails after retries.
            APIParseError: If JSON parsing fails.
        """
        if not artists:
            return {}

        CHUNK_SIZE = 40
        result: dict[str, list[str]] = {}

        # Chunk artists into batches of 40
        for chunk_idx in range(0, len(artists), CHUNK_SIZE):
            chunk = artists[chunk_idx:chunk_idx + CHUNK_SIZE]
            chunk_start = chunk_idx

            try:
                prompt = self._categorize_artists_prompt(chunk)
                response = self._call_api(prompt, system_prompt="Return valid JSON only.")

                # Parse response robustly
                if isinstance(response, dict):
                    parsed = response
                else:
                    # Fallback: try to extract JSON from the response
                    import re
                    content = str(response)
                    obj_match = re.search(r'\{.*\}', content, re.DOTALL)
                    if obj_match:
                        parsed = json.loads(obj_match.group())
                    else:
                        raise APIParseError(f"Failed to parse categorization response for chunk {chunk_start}: no valid JSON found")

                # Validate and extract results
                if not isinstance(parsed, dict):
                    raise APIParseError(
                        f"Failed to parse categorization response for chunk {chunk_start}: expected object, got {type(parsed).__name__}"
                    )

                for artist_name, genres in parsed.items():
                    if not isinstance(artist_name, str) or not artist_name.strip():
                        raise ValueError(
                            f"Failed to parse categorization response for chunk {chunk_start}: artist name must be non-empty string, got '{artist_name}'"
                        )
                    if not isinstance(genres, list):
                        raise TypeError(
                            f"Failed to parse categorization response for chunk {chunk_start}: genres for '{artist_name}' must be a list, got {type(genres).__name__}"
                        )
                    # Normalize genres to lowercase strings
                    normalized_genres = []
                    for g in genres:
                        if isinstance(g, str):
                            normalized_genres.append(g.strip().lower())
                        else:
                            normalized_genres.append(str(g).strip().lower())
                    # Deduplicate while preserving order
                    seen = set()
                    unique_genres = []
                    for g in normalized_genres:
                        if g not in seen:
                            seen.add(g)
                            unique_genres.append(g)
                    result[artist_name.strip()] = unique_genres

            except Exception as e:
                # Check if this is a known error type
                if isinstance(e, (APIConnectionError, APIParseError)):
                    raise
                # Convert to APIParseError for chunk failure
                raise ValueError(
                    f"Failed to categorize chunk {chunk_start} (artists {len(chunk)}): {type(e).__name__}: {e}"
                ) from e

        return result

    def _call_api(
        self,
        prompt: str,
        system_prompt: str | None = None,
        is_cancelled: Callable[[], bool] | None = None
    ) -> dict[str, Any] | None:
        """Call the API endpoint with retry logic.
        
        Args:
            prompt: User prompt to send.
            system_prompt: Optional system message.
            is_cancelled: Optional callback; if True, aborts retries with cancelled error.
            
        Returns:
            Extracted result from API response.
            
        Raises:
            APIKeyError: If no API key configured.
            APITimeoutError: If request times out after retries.
            APIConnectionError: If HTTP error or network failure.
            APIParseError: If JSON parsing fails.
        """
        if not self.api_key:
            logger.warning("No API key configured")
            return self._get_fallback_response(prompt)

        system_content = system_prompt or "Return valid JSON only."
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_content},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.3,
            "max_tokens": self.max_tokens
        }

        max_retries = 2
        base_delay = 0.5  # seconds
        last_exc: Exception | None = None

        for attempt in range(max_retries + 1):
            try:
                data = json.dumps(payload).encode('utf-8')
                req = urllib.request.Request(
                    self.endpoint, 
                    data=data,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {self.api_key}"
                    },
                    method='POST'
                )
                
                with urllib.request.urlopen(req, timeout=30) as response:
                    result = json.loads(response.read().decode('utf-8'))
                    # Log token usage if present
                    if "usage" in result:
                        usage = result["usage"]
                        logger.info(
                            f"Token usage: prompt={usage.get('prompt_tokens', '?')} "
                            f"completion={usage.get('completion_tokens', '?')} "
                            f"total={usage.get('total_tokens', '?')}"
                        )
                    return self._extract_result(result)
                    
            except urllib.error.HTTPError as e:
                last_exc = e
                # Read body for error message
                try:
                    body = e.read().decode('utf-8', errors='ignore')
                    body_excerpt = body[:200] if len(body) > 200 else body
                except Exception:  # noqa: BLE001 - body is best-effort context; the HTTPError itself is the error
                    body_excerpt = ""
                
                error_msg = f"API error: {e.code} {e.reason}"
                if body_excerpt:
                    error_msg += f" - {body_excerpt}"
                
                logger.error(error_msg)
                
                # Check for cancellation
                if is_cancelled and is_cancelled():
                    raise APIConnectionError(f"Request cancelled: {error_msg}")
                
                # Decide whether to retry
                if e.code in (400, 401, 403):
                    # Never retry client errors
                    try:
                        raise APIConnectionError(error_msg)
                    finally:
                        e.close()
                
                if e.code in (500, 502, 503, 504, 429) and attempt < max_retries:
                    # Honor Retry-After header if present
                    retry_after = e.headers.get('Retry-After')
                    if retry_after:
                        try:
                            delay = min(float(retry_after), 10.0)  # Cap at 10s
                        except ValueError:
                            delay = base_delay * (2 ** attempt) + random.uniform(0, 0.5)
                    else:
                        delay = base_delay * (2 ** attempt) + random.uniform(0, 0.5)
                    
                    logger.info(f"Retryable error {e.code}, retrying in {delay:.2f}s (attempt {attempt + 1}/{max_retries})")
                    time.sleep(delay)
                    continue
                
                # No more retries
                try:
                    raise APIConnectionError(error_msg)
                finally:
                    e.close()
                
            except TimeoutError:
                last_exc = exc = APITimeoutError("Request timed out after 30s")
                logger.error(str(exc))
                
                # Check for cancellation
                if is_cancelled and is_cancelled():
                    raise APIConnectionError("Request cancelled: timed out")
                
                if attempt < max_retries:
                    delay = base_delay * (2 ** attempt) + random.uniform(0, 0.5)
                    logger.info(f"Timeout, retrying in {delay:.2f}s (attempt {attempt + 1}/{max_retries})")
                    time.sleep(delay)
                    continue
                
                raise exc
                
            except urllib.error.URLError as e:
                last_exc = exc = APIConnectionError(
                    f"Cannot connect to API: {e.reason}" if hasattr(e, 'reason') else f"Cannot connect to API: {e}"
                )
                logger.error(str(exc))
                
                # Check for cancellation
                if is_cancelled and is_cancelled():
                    raise APIConnectionError("Request cancelled: network error")
                
                if attempt < max_retries and _should_retry_error(exc):
                    delay = base_delay * (2 ** attempt) + random.uniform(0, 0.5)
                    logger.info(f"Network error, retrying in {delay:.2f}s (attempt {attempt + 1}/{max_retries})")
                    time.sleep(delay)
                    continue
                
                raise exc
                
            except ConnectionRefusedError as e:
                last_exc = exc = APIConnectionError(f"Cannot connect to API: Connection refused ({e})")
                logger.error(str(exc))
                
                if is_cancelled and is_cancelled():
                    raise APIConnectionError("Request cancelled: connection refused")
                
                if attempt < max_retries and _should_retry_error(exc):
                    delay = base_delay * (2 ** attempt) + random.uniform(0, 0.5)
                    logger.info(f"Connection refused, retrying in {delay:.2f}s (attempt {attempt + 1}/{max_retries})")
                    time.sleep(delay)
                    continue
                
                raise exc
                
            except (ConnectionError, OSError) as e:
                last_exc = exc = APIConnectionError(f"Cannot connect to API: {e}")
                logger.error(str(exc))
                
                if is_cancelled and is_cancelled():
                    raise APIConnectionError("Request cancelled: connection error")
                
                if attempt < max_retries and _should_retry_error(exc):
                    delay = base_delay * (2 ** attempt) + random.uniform(0, 0.5)
                    logger.info(f"Connection error, retrying in {delay:.2f}s (attempt {attempt + 1}/{max_retries})")
                    time.sleep(delay)
                    continue
                
                raise exc
                
            except json.JSONDecodeError as e:
                error_msg = f"Failed to parse AI response: {e}"
                logger.error(error_msg)
                raise APIParseError(error_msg)
                
            except APIParseError:
                raise
                
            except Exception as e:  # noqa: BLE001
                error_msg = f"AI service error: {e}"
                logger.error(error_msg)
                raise APIConnectionError(error_msg)
        
        # Should not reach here, but just in case
        if last_exc:
            raise last_exc
            


    def _extract_result(self, response: dict[str, Any]) -> dict[str, Any]:
        """Extract JSON from LLM response robustly."""
        content: str | None = None
        try:
            if "choices" not in response or not response["choices"]:
                error_msg = "Failed to parse AI response: no choices in response"
                logger.error(error_msg)
                raise APIParseError(error_msg)
                
            content = response["choices"][0]["message"]["content"]
            if content is None:
                error_msg = "Failed to parse AI response: content is null"
                logger.error(error_msg)
                raise APIParseError(error_msg)
            
            # Primary: use raw_decode which properly handles nested JSON
            decoder = json.JSONDecoder()
            result, _ = decoder.raw_decode(content)
            return result
        except APIParseError:
            raise
        except json.JSONDecodeError:
            # Fallback: try to find JSON-like pattern with regex
            import re
            
            # content is guaranteed to be str here due to the check above
            assert content is not None
            
            # Try object first
            obj_match = re.search(r'\{.*\}', content, re.DOTALL)
            if obj_match:
                try:
                    return json.loads(obj_match.group())
                except json.JSONDecodeError:
                    pass
            
            # Try array
            arr_match = re.search(r'\[.*\]', content, re.DOTALL)
            if arr_match:
                try:
                    return json.loads(arr_match.group())
                except json.JSONDecodeError:
                    pass
            
            error_msg = "Failed to parse AI response: no valid JSON found"
            logger.error(error_msg)
            raise APIParseError(error_msg)
        except (KeyError, IndexError) as e:
            error_msg = f"Failed to parse AI response: {e}"
            logger.error(error_msg)
            raise APIParseError(error_msg)

    def analyze_folder_organization(
        self, folder_structure: dict[str, list[dict[str, str]]], artist_genres: dict[str, list[str]]
    ) -> dict[str, list[dict[str, str]]]:
        """
        Ask the LLM to suggest file moves and folder renames based on folder structure
        and artist genre data from MusicBrainz.

        Args:
            folder_structure: dict mapping folder paths to lists of files with metadata.
                Example: {
                    "/music/Rock": [
                        {"file": "song1.mp3", "artist": "Iron Maiden"},
                        {"file": "song2.mp3", "artist": "Judas Priest"},
                    ],
                    "/music/Metallica": [
                        {"file": "song3.mp3", "artist": "Metallica"},
                    ],
                }
            artist_genres: dict mapping artist names to genre lists.
                Example: {"Iron Maiden": ["heavy metal", "NWOBHM"], ...}

        Returns:
            dict with keys "moves" and "renames":
            {
                "moves": [{"from": str, "to": str, "reason": str}, ...],
                "renames": [{"from": str, "to": str, "reason": str}, ...],
            }
        """
        system_prompt = "You are a music library organizer. Analyze the folder structure and artist genres. Suggest file moves and folder renames. Return valid JSON with 'moves' and 'renames' arrays only, no explanation."
        
        # Cap folder_structure at 20 files per folder
        truncated: dict[str, int] = {}
        bounded_structure: dict[str, list[dict[str, str]]] = {}
        for folder, files in folder_structure.items():
            if len(files) > 20:
                truncated[folder] = len(files) - 20
                bounded_structure[folder] = files[:20]
            else:
                bounded_structure[folder] = files
        
        # Build truncation notice
        truncation_note = ""
        if truncated:
            note_parts = [f"{folder}: {count} file(s) omitted" for folder, count in truncated.items()]
            truncation_note = "\n\nNOTE: The following folders were truncated to 20 files each: " + "; ".join(note_parts)
        
        user_prompt = f"""Analyze this music library structure and suggest organization improvements.

Folder Structure:
{json.dumps(bounded_structure, indent=2)}{truncation_note}

Artist Genres:
{json.dumps(artist_genres, indent=2)}

Return JSON with "moves" and "renames" arrays. Each move has "from", "to", "reason". Each rename has "from", "to", "reason"."""
        
        try:
            result = self._call_api(user_prompt, system_prompt)
            # Ensure result has the expected structure
            if not isinstance(result, dict):
                raise TypeError(f"Expected dict response, got {type(result).__name__}")
            return {
                "moves": result.get("moves", []),
                "renames": result.get("renames", [])
            }
        except (APIConnectionError, APIParseError, APITimeoutError, APIKeyError) as e:
            # Re-raise typed errors wrapped in RuntimeError
            raise RuntimeError(f"AI analysis failed: {type(e).__name__}") from e
        except Exception as e:
            # Wrap unexpected errors
            raise RuntimeError(f"AI analysis failed: {e}") from e

    def _get_fallback_response(self, prompt: str) -> dict[str, Any]:
        """Generate fallback response when API fails."""
        if "similar" in prompt.lower() or "artists like" in prompt.lower():
            return {"artists": ["Unknown Artist"]}
        elif "genre" in prompt.lower():
            return {"genres": ["Unknown Genre"]}
        return {"artist": "Unknown", "title": "Unknown"}
