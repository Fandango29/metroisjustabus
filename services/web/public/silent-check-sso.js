// Entrega o resultado do check-sso silencioso à Web App que abriu o iframe, só para a mesma
// origem (o keycloak-js também recusa mensagens de outra origem). Ver silent-check-sso.html.
parent.postMessage(location.href, location.origin)
