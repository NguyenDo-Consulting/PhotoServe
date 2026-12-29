#!/bin/sh
# Creates the dashboard's HTTPS certificate in the data folder. See readme.md.
set -eu

ip="${LOCAL_IP:?LOCAL_IP is not set}"
out="${DATA_DIR:-/data}/cert"

if [ -e "$out" ]; then
    echo "$out already exists. Delete or rename it first to make a new certificate." >&2
    exit 1
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cd "$work"

# Our own certificate authority (CA), limited to this one address.
# The .invalid name is a dummy: allowing only that name rules out every real website.
cat > ca.cnf <<EOF
[req]
prompt = no
distinguished_name = dn
x509_extensions = ext
[dn]
CN = PhotoServe Home CA
[ext]
basicConstraints = critical, CA:TRUE, pathlen:0
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
nameConstraints = critical, permitted;IP:$ip/255.255.255.255, permitted;DNS:photoserve.invalid
EOF
openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 3650 \
    -config ca.cnf -keyout ca.key -out photoserve-ca.crt

# The dashboard's certificate, signed by that CA.
cat > server.cnf <<EOF
[req]
prompt = no
distinguished_name = dn
[dn]
CN = PhotoServe
[ext]
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
subjectAltName = IP:$ip
EOF
openssl req -new -newkey rsa:2048 -nodes -sha256 \
    -config server.cnf -keyout photoserve.key -out server.csr
openssl x509 -req -sha256 -days 3650 -in server.csr -CA photoserve-ca.crt -CAkey ca.key \
    -CAcreateserial -extfile server.cnf -extensions ext -out photoserve.crt

# The CA's key (ca.key) is deliberately not kept, so nothing else can be signed with it.
mkdir -p "$out"
cp photoserve-ca.crt photoserve.crt photoserve.key "$out/"
echo "Created a certificate for https://$ip in $out"
