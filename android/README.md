# MSC Control Center Android

Internal Android WebView shell for the MSC Control Center.

- Enter the configured LAN endpoint on local Wi-Fi, or the owner's direct `https://<public-dns-hostname>/msc` address for LTE/5G/external Wi-Fi. No VPN client is required for direct HTTPS.
- Enroll and approve the device on the LAN first. Use a publicly trusted TLS certificate on the direct edge; do not bypass certificate errors. Changing the address does not require generating a new device key for the same MSC Connector.
- Preserves the exact configured MSC path instead of appending routes.
- Supports JavaScript and DOM storage used by the Control Center.
- Supports single and multi-file browser uploads through Android's document picker, so Ingest file drops work from the app.
- Home, Reload, and Server controls remain available above the web surface.
- The web UI and backend update with the MSC server; native rebuilds are only needed when this Android wrapper changes.

## Internal signing

This private development build uses a repository-stored internal debug signing key so subsequent CI builds can update the same canonical Android package. It is for private MSC development only and must not be reused for a public/production app.


## Fold / large-screen behavior

The native shell is adaptive rather than phone-fixed:

- compact windows keep the native chrome above the live MSC web surface;
- medium and expanded windows move native controls into a side pane;
- a separating vertical hinge creates two logical panes with the hinge kept clear;
- a separating horizontal/tabletop fold keeps controls and content on opposite sides of the fold;
- posture and window class are shown in the native chrome for owner diagnostics;
- the activity is explicitly resizable and responds to window changes through AndroidX WindowManager.

The Fold layer changes only native chrome/layout. Device enrollment, Android Keystore identity,
notifications, uploads, WebView session behavior, and verified in-place APK updates keep their
existing trust and persistence boundaries.
