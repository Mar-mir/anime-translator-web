import unittest
from unittest.mock import Mock, patch

from translator import translate_batch


class SubtitleTranslationTests(unittest.TestCase):
    def test_requested_target_language_is_sent_to_model(self):
        response = Mock()
        response.json.return_value = {"choices": [{"message": {"content": "1. Hola"}}]}
        with patch("translator.requests.post", return_value=response) as post:
            result = translate_batch(["Hello"], api_key="test", target_language="Spanish", provider="openai")
        payload = post.call_args.kwargs["json"]
        self.assertIn("into Spanish", payload["messages"][1]["content"])
        self.assertEqual(result, ["Hola"])

    def test_google_provider_uses_generate_content(self):
        response = Mock()
        response.json.return_value = {"candidates": [{"content": {"parts": [{"text": "1. Hola"}]}}]}
        with patch("translator.requests.post", return_value=response) as post:
            result = translate_batch(
                ["Hello"], api_key="test", model="gemini-2.0-flash",
                provider="google", target_language="Spanish",
            )
        url = post.call_args.args[0]
        self.assertIn(":generateContent", url)
        self.assertEqual(post.call_args.kwargs["params"], {"key": "test"})
        self.assertIn("into Spanish", post.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"])
        self.assertEqual(result, ["Hola"])


if __name__ == "__main__":
    unittest.main()
