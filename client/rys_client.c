#include "rys_client.h"
#include <curl/curl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define RESPONSE_LIMIT (16u * 1024u * 1024u)
struct rys_client { CURL *session; uint16_t port; };
struct buffer { char *data; size_t used, capacity; rys_http_result error; };

static size_t collect(char *chunk, size_t width, size_t count, void *user)
{
    struct buffer *buf = user;
    if (width && count > (RESPONSE_LIMIT - buf->used) / width) {
        buf->error = RYS_HTTP_LIMIT;
        return 0;
    }
    size_t bytes = width * count;
    size_t need = buf->used + bytes + 1;
    if (need > buf->capacity) {
        size_t capacity = buf->capacity ? buf->capacity : 4096;
        while (capacity < need) capacity *= 2;
        if (capacity > RESPONSE_LIMIT + 1) capacity = RESPONSE_LIMIT + 1;
        char *data = realloc(buf->data, capacity);
        if (!data) { buf->error = RYS_HTTP_MEMORY; return 0; }
        buf->capacity = capacity;
        buf->data = data;
    }
    memcpy(buf->data + buf->used, chunk, bytes);
    buf->used += bytes;
    buf->data[buf->used] = '\0';
    return bytes;
}

rys_client *rys_client_open_v1(uint16_t port)
{
    if (!port) return NULL;
    rys_client *client = calloc(1, sizeof(*client));
    if (!client) return NULL;
    client->port = port;
    client->session = curl_easy_init();
    CURL *session = client->session;
    if (!session || curl_easy_setopt(session, CURLOPT_WRITEFUNCTION, collect) ||
        curl_easy_setopt(session, CURLOPT_PROXY, "") ||
        curl_easy_setopt(session, CURLOPT_NOSIGNAL, 1L) ||
        curl_easy_setopt(session, CURLOPT_CONNECTTIMEOUT_MS, 2000L) ||
        curl_easy_setopt(session, CURLOPT_TIMEOUT_MS, 6000L)) {
        rys_client_close_v1(client);
        return NULL;
    }
    return client;
}

void rys_client_close_v1(rys_client *client)
{
    if (client) {
        if (client->session) curl_easy_cleanup(client->session);
        free(client);
    }
}

void rys_response_free_v1(rys_response_v1 *response)
{
    if (response) {
        free(response->json);
        *response = (rys_response_v1){0};
    }
}

static int filter_ok(const char *word)
{
    if (!word) return 1;
    size_t n = 0;
    for (; word[n]; n++) {
        char c = word[n];
        if (n == 16 || !((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'))) return 0;
    }
    return n != 0;
}

rys_http_result rys_client_query_v1(rys_client *client, rys_resource resource,
    const char *coin, const char *state, unsigned limit, rys_response_v1 *response)
{
    return rys_client_query_page_v1(client, resource, coin, state, limit, 0, response);
}

rys_http_result rys_client_query_page_v1(rys_client *client, rys_resource resource,
    const char *coin, const char *state, unsigned limit, unsigned offset, rys_response_v1 *response)
{
    static const char *const resources[] = {"status", "offers", "windows"};
    char url[180], page[24] = "", skip[24] = "";
    if (!response) return RYS_HTTP_INVALID;
    *response = (rys_response_v1){0};
    if (!client || (unsigned)resource > RYS_WINDOWS || limit > 100 || offset > 1000000 ||
        !filter_ok(coin) || !filter_ok(state) ||
        (resource == RYS_STATUS && (coin || state || limit || offset))) return RYS_HTTP_INVALID;
    if (limit) snprintf(page, sizeof(page), "limit=%u", limit);
    if (offset) snprintf(skip, sizeof(skip), "%coffset=%u", (coin || state || limit) ? '&' : '?', offset);
    int n = snprintf(url, sizeof(url), "http://127.0.0.1:%u/api/v1/%s%s%s%s%s%s%s%s%s%s",
        (unsigned)client->port, resources[resource], (coin || state || limit) ? "?" : "",
        coin ? "coin=" : "", coin ? coin : "", coin && state ? "&" : "",
        state ? "state=" : "", state ? state : "", limit && (coin || state) ? "&" : "", page, skip);
    if (n < 0 || (size_t)n >= sizeof(url)) return RYS_HTTP_INVALID;
    struct buffer body = {0};
    CURL *session = client->session;
    if (curl_easy_setopt(session, CURLOPT_URL, url) ||
        curl_easy_setopt(session, CURLOPT_WRITEDATA, &body)) return RYS_HTTP_NETWORK;
    CURLcode result = curl_easy_perform(session);
    if (result != CURLE_OK || curl_easy_getinfo(session, CURLINFO_RESPONSE_CODE, &response->http_status)) {
        free(body.data);
        return body.error ? body.error : RYS_HTTP_NETWORK;
    }
    response->json = body.data;
    response->size = body.used;
    return response->http_status == 200 ? RYS_HTTP_OK : RYS_HTTP_RESPONSE;
}
