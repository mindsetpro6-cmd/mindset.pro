# Configuração do login Google e Apple

O código suporta Google por ID token nativo e Apple por OAuth no browser com
retorno através de Android App Link verificado. Ambos terminam numa sessão
Supabase, que a API converte para o formato de sessão já usado pela aplicação.

## Google

1. No Google Cloud, cria um OAuth Client ID do tipo **Android** para o pacote
   `org.mindsetpro.mobile`, usando o SHA-1 da assinatura de cada build.
2. Cria também um OAuth Client ID do tipo **Web application**. Configura este
   Web Client ID como cliente Google no Supabase Auth.
3. Gera o APK com o Web Client ID (não é uma palavra-passe):

   ```powershell
   .\gradlew.bat :app:assembleDebug -PGOOGLE_SERVER_CLIENT_ID=123456789-example.apps.googleusercontent.com
   ```

4. Para builds de release, regista também o SHA-1 da chave de release na
   Google Cloud. Não reutilizes o fingerprint de debug para a publicação.

## Apple

1. No Apple Developer, ativa Sign in with Apple no App ID principal e cria um
   Services ID associado a esse App ID.
2. No Services ID, regista o domínio `mindset-pro.onrender.com` e o URL de
   retorno `https://mindset-pro.onrender.com/auth/apple/callback`.
3. Configura o provedor Apple no Supabase Auth com Team ID, Services ID,
   Key ID e a chave privada Apple. O Services ID deve estar entre os Client IDs
   aceites pelo provedor.
4. No Render, configura estas variáveis no serviço da API:

   - `APPLE_CLIENT_ID`: Services ID do Apple Developer.
   - `APPLE_REDIRECT_URI`: `https://mindset-pro.onrender.com/auth/apple/callback`.
   - `APP_AUTH_REDIRECT_URI`: `https://mindset-pro.onrender.com/auth/apple/app-callback`.
   - `SOCIAL_AUTH_STATE_SECRET`: valor aleatório longo, exclusivo do servidor.
   - `ANDROID_APP_SHA256_FINGERPRINTS`: fingerprints SHA-256 separados por
     vírgulas. O valor por omissão corresponde ao certificado de debug atual;
     adiciona o certificado de release antes de publicar.

O endpoint `/.well-known/assetlinks.json` serve a associação do App Link.
Confirma-a no Android depois do deploy; se o domínio não estiver verificado,
o Android pode deixar o callback no browser em vez de o entregar à app.

## Primeira autenticação

Se o utilizador ainda não tiver perfil MINDSET PRO, o servidor pede nome, tipo
de aluno e classe. O perfil é criado só após autenticação válida do provedor.
O email devolvido por Google/Apple é preservado; não se inventa um endereço
`@mindset.arca.mz` para identidades externas.

As credenciais do Apple e Google ficam no Supabase/Render. A chave privada Apple
e os client secrets nunca devem entrar no repositório nem no APK.
