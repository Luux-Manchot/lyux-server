# Construit depuis le contexte "apps/" :
#   docker build -f hub/Dockerfile -t lyux-hub .
FROM nginx:1.27-alpine

LABEL org.opencontainers.image.title="LyuX Hub" \
      org.opencontainers.image.description="Portail d'entree des services LyuX (Admin UI, LAM, GLPI, supervision)"

COPY hub/nginx.conf /etc/nginx/conf.d/default.conf
COPY hub/www/ /usr/share/nginx/html/
COPY hub/base1/ /usr/share/nginx/html/base1/

EXPOSE 80
