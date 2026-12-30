#pragma once

#include "cloud_state.hpp"
#include "esp_tls_errors.h"
#include "mbedtls/net_sockets.h"
#include "mbedtls/ssl.h"

namespace petfeeder::onenet {
// ESP-TLS can report the magnitude of a negative Mbed TLS error.
// Match the entire code, never mask out a higher-level verification error.
inline Error classify_failure(int refusal, uint32_t verify_flags, int stack, int esp = 0)
{
    if (refusal == 4 || refusal == 5) return Error::Authentication;
    if (verify_flags) return Error::Tls;
    // MQTT 3.1.1 protocol version and client ID require configuration changes.
    if (refusal == 1 || refusal == 2) return Error::Configuration;
    switch (esp) {
    case ESP_ERR_MBEDTLS_X509_CRT_PARSE_FAILED:
    case ESP_ERR_MBEDTLS_CERT_PARTLY_OK:
    case ESP_ERR_MBEDTLS_SSL_SET_HOSTNAME_FAILED:
    case ESP_ERR_MBEDTLS_SSL_CONF_OWN_CERT_FAILED:
    case ESP_ERR_MBEDTLS_SSL_CONF_PSK_FAILED:
    case ESP_ERR_MBEDTLS_PK_PARSE_KEY_FAILED:
    case ESP_ERR_MBEDTLS_SSL_CONFIG_DEFAULTS_FAILED:
    case ESP_ERR_MBEDTLS_SSL_CONF_ALPN_PROTOCOLS_FAILED:
    case ESP_ERR_ESP_TLS_UNSUPPORTED_PROTOCOL_FAMILY:
        return Error::Configuration;
    }
    if (!stack) {
        // Without a transport cause do not guess why the handshake failed.
        if (esp == ESP_ERR_MBEDTLS_SSL_HANDSHAKE_FAILED) return Error::Tls;
        return Error::Transport;
    }
    switch (stack > 0 ? -stack : stack) {
    case MBEDTLS_ERR_NET_CONN_RESET:
    case MBEDTLS_ERR_NET_RECV_FAILED:
    case MBEDTLS_ERR_NET_SEND_FAILED:
    case MBEDTLS_ERR_SSL_CONN_EOF:
    case MBEDTLS_ERR_SSL_PEER_CLOSE_NOTIFY:
    case MBEDTLS_ERR_SSL_TIMEOUT:
        return Error::Transport;
    default:
        // Includes X.509 failures even when socket errno is set.
        return Error::Tls;
    }
}
} // namespace petfeeder::onenet
