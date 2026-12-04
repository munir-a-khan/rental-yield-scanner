#ifndef RYS_CLIENT_H
#define RYS_CLIENT_H

#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef struct rys_client rys_client;
typedef enum { RYS_STATUS, RYS_OFFERS, RYS_WINDOWS } rys_resource;
typedef enum { RYS_HTTP_OK, RYS_HTTP_INVALID, RYS_HTTP_NETWORK, RYS_HTTP_LIMIT,
               RYS_HTTP_MEMORY, RYS_HTTP_RESPONSE } rys_http_result;

typedef struct {
    long http_status;
    char *json;
    size_t size;
} rys_response_v1;

/* Client connects to 127.0.0.1. Use one handle per thread. Set up libcurl's
 * process-wide state before starting threads if required by your libcurl build. */
rys_client *rys_client_open_v1(uint16_t port);
void rys_client_close_v1(rys_client *client);

/* coin and state may be NULL. Use 0 for the server's default limit.
 * Status takes no filters. On RYS_HTTP_RESPONSE, inspect http_status and
 * any JSON error body. A successful HTTP response can describe a stale scan.
 * Release the response before reusing it. */
rys_http_result rys_client_query_v1(rys_client *client, rys_resource resource,
    const char *coin, const char *state, unsigned limit, rys_response_v1 *response);
/* Continue a list using the previous page's offset + count while has_more
 * is true. Check generated_at across pages when collecting one snapshot. */
rys_http_result rys_client_query_page_v1(rys_client *client, rys_resource resource,
    const char *coin, const char *state, unsigned limit, unsigned offset, rys_response_v1 *response);
void rys_response_free_v1(rys_response_v1 *response);
#ifdef __cplusplus
}
#endif
#endif
