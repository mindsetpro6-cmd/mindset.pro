import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import app, _ler_estado_apple


class SocialAuthRouteTests(unittest.TestCase):
    def test_apple_start_constroi_url_e_estado_assinado(self):
        with patch.dict(os.environ, {
            "APPLE_CLIENT_ID": "mz.arca.mindset.service",
            "APPLE_REDIRECT_URI": "https://mindset-pro.onrender.com/auth/apple/callback",
            "APP_AUTH_REDIRECT_URI": "https://mindset-pro.onrender.com/auth/apple/app-callback",
            "SOCIAL_AUTH_STATE_SECRET": "test-secret",
        }):
            response = TestClient(app).get("/auth/apple/start")
            self.assertEqual(response.status_code, 200)
            result = response.json()
            self.assertIn("appleid.apple.com/auth/authorize?", result["authorization_url"])
            self.assertEqual(result["app_redirect_uri"], "https://mindset-pro.onrender.com/auth/apple/app-callback")
            self.assertTrue(_ler_estado_apple(result["state"]))

    def test_apple_state_modificado_e_rejeitado(self):
        with patch.dict(os.environ, {"SOCIAL_AUTH_STATE_SECRET": "test-secret"}):
            response = TestClient(app).get("/auth/apple/start", headers={})
            # Start is expected to be unavailable without the configured Apple client ID.
            self.assertEqual(response.status_code, 503)

            from backend.main import _criar_estado_apple
            state = _criar_estado_apple("nonce-value")
            with self.assertRaises(Exception):
                _ler_estado_apple(state + "x")

    def test_provedor_social_desconhecido_e_rejeitado(self):
        response = TestClient(app).post("/auth/social", json={
            "provider": "facebook",
            "id_token": "a-valid-looking-token-value",
        })
        self.assertEqual(response.status_code, 400)

    def test_assetlinks_associa_a_app_android_existente(self):
        response = TestClient(app).get("/.well-known/assetlinks.json")
        self.assertEqual(response.status_code, 200)
        target = response.json()[0]["target"]
        self.assertEqual(target["package_name"], "org.mindsetpro.mobile")
        self.assertTrue(target["sha256_cert_fingerprints"])


if __name__ == "__main__":
    unittest.main()
