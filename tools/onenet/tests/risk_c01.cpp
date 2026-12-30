// Host test: build with controller.cpp, the component includes and Mbed TLS headers.
// Use -ffunction-sections -fdata-sections -Wl,--gc-sections to omit unrelated ports.
#include "controller.hpp"
#include "retry.hpp"
#include "mbedtls/x509.h"
#include <cassert>
#include <cstdio>

using namespace petfeeder::onenet;

static void online(Link &link, int64_t now)
{
    assert(link.poll(now, true, true, true) == Action::Start);
    link.connected(now);
    for (unsigned i = 0; i < subscription_count; ++i) link.suback(i, true, now);
    assert(link.state().subscribed);
}

int main()
{
    assert(classify_failure(0, 0, 0, ESP_ERR_MBEDTLS_SSL_HANDSHAKE_FAILED) == Error::Tls);
    assert(classify_failure(0, 0, MBEDTLS_ERR_NET_RECV_FAILED,
                            ESP_ERR_MBEDTLS_X509_CRT_PARSE_FAILED) == Error::Configuration);
    assert(classify_failure(0, 0, 0, ESP_ERR_ESP_TLS_CONNECTION_TIMEOUT) == Error::Transport);
    for (int code : {MBEDTLS_ERR_NET_CONN_RESET, MBEDTLS_ERR_NET_RECV_FAILED,
                     MBEDTLS_ERR_NET_SEND_FAILED, MBEDTLS_ERR_SSL_CONN_EOF,
                     MBEDTLS_ERR_SSL_PEER_CLOSE_NOTIFY, MBEDTLS_ERR_SSL_TIMEOUT}) {
        for (int stack : {code, -code}) {
            assert(classify_failure(0, 1, stack) == Error::Tls);
            assert(classify_failure(5, 0, stack) == Error::Authentication);
            Link link(true, true, false);
            online(link, 0);
            link.fail(classify_failure(0, 0, stack), 10);
            assert(link.poll(10, false, true, true) == Action::Stop);
            assert(link.poll(11, true, true, true) == Action::None);
            assert(link.poll(1010, true, false, true) == Action::None);
            assert(link.poll(1011, true, true, false) == Action::None);
            online(link, 1012);
            link.fail(Error::Transport, 2000);
            assert(link.poll(2001, true, true, true) == Action::Stop);
            online(link, 3000);
        }
    }
    for (Error err : {classify_failure(0, 0, MBEDTLS_ERR_X509_CERT_VERIFY_FAILED),
                      classify_failure(0, 0, -MBEDTLS_ERR_X509_CERT_VERIFY_FAILED),
                      classify_failure(0, 1, 0), classify_failure(0, 0, -1),
                      classify_failure(1, 0, 0), classify_failure(2, 0, 0),
                      classify_failure(4, 0, 0), classify_failure(5, 0, 0)}) {
        Link link(true, true, false);
        online(link, 0);
        link.fail(Error::Transport, 10);
        link.fail(err, 11);
        assert(link.poll(12, false, true, true) == Action::Stop);
        assert(link.poll(90000, true, true, true) == Action::None);
        assert(link.state().phase == Phase::Fault);
    }
    Link link(true, true, false);
    int64_t t = 0;
    assert(link.poll(t, true, true, true) == Action::Start);
    for (int wait : {1000, 2000, 4000, 8000, 16000, 30000, 30000}) {
        link.fail(classify_failure(3, 0, 0), t);
        assert(link.poll(t, true, true, true) == Action::Stop);
        t += wait;
        assert(link.poll(t-1, true, true, true) == Action::None);
        assert(link.poll(t, true, true, true) == Action::Start);
    }
    std::puts("PASS: 12 transport cases, 8 latched faults, 7 backoff intervals");
}
