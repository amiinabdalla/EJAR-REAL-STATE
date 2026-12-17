import unittest
from password_tokens import issue_token, verify_token, token_user_id, session_stamp, trusted_origin

class PasswordTokenTests(unittest.TestCase):
    def test_valid_and_expired(self):
        token = issue_token("test-secret", 42, "hash-one", now=1000)
        self.assertEqual(token_user_id(token, now=1000), 42)
        self.assertTrue(verify_token("test-secret", token, 42, "hash-one", now=1899))
        self.assertFalse(verify_token("test-secret", token, 42, "hash-one", now=1900))
        self.assertIsNone(token_user_id(token, now=999))

    def test_token_bound_to_account_password_and_secret(self):
        token = issue_token("test-secret", 42, "hash-one", now=1000)
        self.assertFalse(verify_token("test-secret", token, 41, "hash-one", now=1000))
        self.assertFalse(verify_token("test-secret", token, 42, "new-hash", now=1000))
        self.assertFalse(verify_token("other-secret", token, 42, "hash-one", now=1000))
        tampered = token[:-1] + ("a" if token[-1] != "a" else "b")
        self.assertFalse(verify_token("test-secret", tampered, 42, "hash-one", now=1000))

    def test_random_malformed_and_session(self):
        self.assertNotEqual(issue_token("secret", 1, "hash", now=1), issue_token("secret", 1, "hash", now=1))
        for malformed in ("", "oops", "1.1.foo.bar"):
            self.assertIsNone(token_user_id(malformed, now=1))
        self.assertNotEqual(session_stamp("secret", 1, "hash1"), session_stamp("secret", 1, "hash2"))
        self.assertNotEqual(session_stamp("secret", 1, "hash1"), session_stamp("secret", 2, "hash1"))

    def test_trusted_origin(self):
        self.assertEqual(trusted_origin("https://example.com/", True), "https://example.com")
        self.assertEqual(trusted_origin("http://127.0.0.1:5000"), "http://127.0.0.1:5000")
        for bad in ("http://example.com", "https://user@host", "https://host/path", "https://host?foo=1", "https://host#bar"):
            with self.assertRaises(ValueError):
                trusted_origin(bad, True)

if __name__ == "__main__":
    unittest.main()
