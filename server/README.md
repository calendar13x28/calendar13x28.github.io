# kalendar13x28-sync

Malý server pro synchronizaci aplikace Kalendář 13 × 28 (https://calendar13x28.github.io) s Google Kalendářem.

- `POST /api/google` s `action: exchange | refresh | revoke`
- Přijímá jen požadavky z https://calendar13x28.github.io.
- Nic neukládá. Dlouhodobé přihlášení Googlu vrací aplikaci zašifrované (AES-256-GCM) klíčem `ENC_KEY`.
- Proměnné prostředí: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `ENC_KEY` (nastavené ve Vercelu, ne v kódu).

Nasazeno na Vercelu jako projekt `kalendar13x28-sync`, adresa https://kalendar13x28-sync.vercel.app/api/google.
Tajné hodnoty jsou jen v nastavení projektu na Vercelu, v tomto repozitáři nejsou.
