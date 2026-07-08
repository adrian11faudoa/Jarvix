# SSL Certificates

This directory must contain `cert.pem` and `key.pem` for the Nginx
`docker-compose.yml` `prod`/`nginx` profile to start successfully
(see `nginx/nginx.conf`, which references `/etc/nginx/ssl/cert.pem`
and `/etc/nginx/ssl/key.pem`).

In the real AWS deployment, **TLS termination happens at the ALB / CloudFront**
via an ACM certificate (see `aws/terraform/variables.tf` → `acm_certificate_arn`),
so this directory is only needed if you run the `nginx` Docker Compose profile
standalone (e.g. for local HTTPS testing or a non-AWS VM deployment).

## Generate a self-signed cert for local testing

```bash
openssl req -x509 -nodes -days 365 \
  -newkey rsa:2048 \
  -keyout key.pem \
  -out cert.pem \
  -subj "/C=US/ST=Dev/L=Local/O=JARVIX/CN=localhost"
```

## Use a real certificate (Let's Encrypt) on a standalone VM

```bash
certbot certonly --standalone -d jarvix.yourdomain.com
cp /etc/letsencrypt/live/jarvix.yourdomain.com/fullchain.pem cert.pem
cp /etc/letsencrypt/live/jarvix.yourdomain.com/privkey.pem key.pem
```

Never commit real `cert.pem` / `key.pem` files to version control.
This directory's contents (besides this file) are gitignored.
