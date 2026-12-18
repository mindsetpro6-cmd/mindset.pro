# MINDSET PRO Voice Service

This service adds Portuguese audio transcription and speech synthesis for the desktop app. Audio is sent from the app to this service and then to OpenAI. The service does not deliberately retain recordings; the framework may temporarily spool uploads while processing a request.

## Deploy to Render

1. Push the `voice_service` directory to a private GitHub repository, or connect this repository and set the service root directory to `voice_service`.
2. Create a Render Web Service using `render.yaml` (or use the commands in that file).
   The blueprint selects Render's paid `starter` plan; check the current price and choose a different plan in Render if needed before creating the service.
3. Set `OPENAI_API_KEY` and `VOICE_SERVICE_TOKEN` as Render secrets. Generate a long token locally, for example with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Never put either secret in source control or in chat.
4. Deploy and check `https://<service-name>.onrender.com/health`.
5. On each development computer, set `MINDSET_VOICE_API_URL` to the service URL and `MINDSET_VOICE_API_TOKEN` to the same service token, then restart MINDSET PRO.
6. Install the desktop microphone dependency from the MINDSET PRO root with `python -m pip install -r requirements-voice.txt`.
7. In a chat, select **Gravar**, speak, select **Parar**, review the transcription in the message field, and send it. Use **Ouvir** under an AI response for speech playback.

The desktop app must not contain the OpenAI API key. The shared voice token is a development setup only: it can be extracted from a distributed desktop app. Before distributing to students, replace it with per-user authentication issued by the MINDSET PRO backend.

## Limits

- Audio uploads are limited to 25 MB.
- Text-to-speech input is limited to 4,000 characters.
- Transcription is requested in Portuguese.
- OpenAI usage is billed to the account that owns `OPENAI_API_KEY`; configure usage limits in that account.
