# Nori viewer

[English](#english) · [Polski](#polski)

## English

The optional viewer renders the aquarium from live positions. It only serves a dashboard, its graphics and a filtered state. Control requests, the lab, family records and data exports are unavailable. It never opens the aquarium database.

For a **local preview** on the same machine as Nori, run `python3 program/watch.py` and open [the viewer](http://127.0.0.1:8766/). Stop it before setting up private access.

### Private access from a phone

Keep Nori on loopback on the Pi. Use a Mac on the same LAN as the Pi, with the Mac and phone signed into the same Tailscale account. The Mac must stay awake and connected. The Pi needs SSH and curl. It can remain outside Tailscale.

1. On the Mac, create a dedicated SSH key and verify the Pi host key against the device before storing it in a dedicated known-hosts file. Keep the private key on the Mac.
2. On the Pi, append **one** restricted public key entry for the aquarium account. The template below assumes OpenSSH and the standard Nori port. Replace the placeholder with the public key data. Keep the forced command on the same line. It only reads a fixed local URL and ignores the requested command.
3. Start the viewer on the Mac with the SSH and identity options below. Use a free local port, by default 8766. The example uses an unused HTTPS port 8445. Check existing routes before enabling it. For persistence, launch the viewer as a user service after login with absolute paths and the Tailscale CLI in its PATH.
4. Open the HTTPS address printed by [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) on the phone. Add `?widok=akwarium` for the tank alone. Never forward the control port to Serve or enable Funnel for this viewer.

```text
restrict,command="while IFS= read -r request; do /usr/bin/curl -q --noproxy '*' -fs --max-time 3 'http://127.0.0.1:8765/api/state?panel=1'; echo; done" ssh-ed25519 PUBLIC_KEY_DATA nori-viewer
```

```sh
python3 -B program/watch.py --tailscale-owner --ssh-host USER@PI_HOST \
  --key /path/to/dedicated-key --known-hosts /path/to/verified-hosts
```

In another terminal on the Mac, after checking the local viewer and the available ports, run

```sh
tailscale serve status
tailscale serve --bg --https=8445 http://127.0.0.1:8766
```

The viewer checks the login header that Serve supplies against the Mac's Tailscale login at viewer startup. It assumes a trusted Mac. Other processes on that machine can supply local headers. A missing or different identity gets HTTP 403. A disconnected Pi returns 503 and the viewer retries. Access is tied to the account, so other devices signed into that account can view it too. Refresh the viewer service after changing accounts.

To disconnect this route, use `tailscale serve --https=8445 off` for the example port, stop the viewer and disable its autostart. Revoke the dedicated entry on the Pi if retiring the viewer. Keep other Serve routes and SSH keys intact.

## Polski

Podgląd rysuje rybki z bieżących pozycji. Udostępnia panel, grafiki i ograniczony stan. Nie otwiera bazy, nie wykonuje zmian i nie udostępnia laboratorium, rodowodów ani eksportu CSV.

**Próba lokalna.** Na komputerze z działającym Nori uruchom `python3 program/watch.py` i otwórz [podgląd po polsku](http://127.0.0.1:8766/?lang=pl). Zatrzymaj go przed uruchomieniem wariantu prywatnego.

**Podgląd na telefonie.** Mac i Pi powinny być w tej samej sieci lokalnej. Mac i telefon korzystają z tego samego konta Tailscale. Mac musi być wybudzony i podłączony. Na Pi wystarczą SSH i curl. Panel sterowania pozostaje dostępny lokalnie na Pi.

1. Na Macu utwórz osobny klucz SSH. Sprawdź tożsamość Pi na urządzeniu, a klucz hosta zapisz w osobnym pliku. Klucz prywatny zostaje na Macu.
2. W pliku `authorized_keys` konta na Pi dodaj klucz publiczny z ograniczeniem pokazanym wyżej. W miejsce `PUBLIC_KEY_DATA` wstaw dane klucza publicznego. Zachowaj całą linię wraz z poleceniem odczytującym stały adres.
3. Na Macu wykonaj pokazane wyżej polecenie `watch.py` z opcją `--tailscale-owner`, własnym adresem SSH i ścieżkami. Przy autostarcie po zalogowaniu użyj pełnych ścieżek i zapewnij dostęp do polecenia `tailscale`.
4. W drugim terminalu sprawdź zajęte porty i włącz [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) dla usługi podglądu. Przykład używa wolnego portu HTTPS 8445 i lokalnego 8766. Nie przekazuj portu sterowania i nie włączaj Funnel.
5. Otwórz na telefonie adres HTTPS wypisany przez Serve. Dopisz `?lang=pl` dla polskiego panelu albo `?widok=akwarium&lang=pl` dla samej laguny.

Podgląd porównuje tożsamość przekazaną przez Serve z kontem Tailscale Maca przy starcie usługi. Inne urządzenia na tym samym koncie również mogą oglądać akwarium. Procesy działające lokalnie na Macu mogą podać własne nagłówki, więc używaj zaufanego Maca. Po zmianie konta uruchom usługę ponownie. Brak zgodnej tożsamości daje błąd 403. Brak połączenia z Pi daje błąd 503 i podgląd ponawia próbę.

Aby wyłączyć przykładową trasę, wykonaj `tailscale serve --https=8445 off`, zatrzymaj podgląd i wyłącz jego autostart. Przy trwałym wycofaniu usuń na Pi wyłącznie dedykowany wpis Nori. Pozostałe trasy i klucze zostaw bez zmian.
