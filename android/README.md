# MSC Control Center Android

Internal Android WebView shell for the MSC Control Center.

- Default MSC endpoint: `http://192.168.1.195:8010/msc`
- Preserves the exact configured MSC path instead of appending routes.
- Supports JavaScript and DOM storage used by the Control Center.
- Supports single and multi-file browser uploads through Android's document picker, so Ingest file drops work from the app.
- Home, Reload, and Server controls remain available above the web surface.
- The web UI and backend update with the MSC server; native rebuilds are only needed when this Android wrapper changes.

## Internal signing

This private development build uses a repository-stored internal debug signing key so subsequent CI builds can update the same canonical Android package. It is for private MSC development only and must not be reused for a public/production app.
