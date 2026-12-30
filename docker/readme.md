Before the first start, copy `.env.example` to `.env` and set `DEVICE_ID` to your frame's ID.

Set up the NAS on the dashboard: http://192.168.1.22:8092, then Settings > NAS.

The settings are saved in `data/nas.json`, including the password in plain text, so don't share or
commit that file. To move PhotoServe to another machine, copy the whole `data` folder with it.

The first time you open Settings, you create a password for it. If you forget it, delete
`data/auth.json`, run `podman compose restart` and open Settings to create a new one right away,
since anyone on the network could create it until then.

podman compose up -d --build

if above doesn't work
[Environment]::SetEnvironmentVariable("DOCKER_HOST", "npipe:////./pipe/podman-machine-default", "User")
$env:DOCKER_HOST = "npipe:////./pipe/podman-machine-default"
podman compose up -d --build
podman compose logs -f -t

## Changing the dashboard pages

The pages are a React app in `frontend/`. The image build compiles them, so running PhotoServe doesn't
need Node. To see changes as you make them, install Node, then run this in `frontend/`:

    npm install
    $env:PHOTOSERVE_URL = "http://192.168.1.22:8092"
    npm run dev

This uses the running PhotoServe, so any settings you save there are real.

## HTTPS certificate (for installing the dashboard as an app on Android)

iPhones don't need this: open http://192.168.1.22:8092 in Safari, then Share > Add to Home Screen.

### Create it

Check that `LOCAL_IP` in docker-compose.yml is this machine's address, then run these
in the folder with docker-compose.yml:

    podman compose up -d --build
    podman compose exec photoserve sh /app/make-cert.sh
    podman compose restart

### Where the files go

The script puts them in `data/cert/`, next to docker-compose.yml. PhotoServe looks for them there
when it starts:

| File | What it's for |
| --- | --- |
| `photoserve-ca.crt` | Install this one on each Android phone |
| `photoserve.crt` | The dashboard's certificate. Stays on the server |
| `photoserve.key` | The dashboard's private key. Stays on the server; never share it |

Back up `data/cert/` if you move PhotoServe to another machine. If it's lost, you have to make a new
certificate and install it on every phone again.

### On each Android phone

1. Copy `photoserve-ca.crt` to the phone (USB, email, etc.).
2. In Settings, search for "CA certificate", choose the file and accept the warning.
   The menu names vary by phone.
3. In Chrome, open https://192.168.1.22:8443, then tap the three-dot menu > Add to Home screen > Install.

### Making a new one

Needed if the server's address changes, or after 10 years when the certificate expires.

1. If the address changed, update `LOCAL_IP` in docker-compose.yml.
2. Delete or rename `data/cert`.
3. Follow "Create it" again.
4. On each phone, remove the old "PhotoServe Home CA" certificate and install the new one.
   If the address changed, also delete the app and install it again.

To check when it expires:

    podman compose exec photoserve openssl x509 -enddate -noout -in /data/cert/photoserve.crt
