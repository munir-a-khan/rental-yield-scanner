#include "rys_client.h"
#include <stdio.h>
#include <stdlib.h>

/* Query the most profitable modeled Pearl offers on a running local scanner. */
int main(int argc, char **argv)
{
    char *end = NULL;
    long port = argc == 1 ? 8787 : strtol(argv[1], &end, 10);
    if (argc > 3 || (argc >= 2 && (!argv[1][0] || *end)) || port < 1 || port > 65535) return 2;
    long offset = argc == 3 ? strtol(argv[2], &end, 10) : 0;
    if ((argc == 3 && (!argv[2][0] || *end)) || offset < 0 || offset > 1000000) return 2;
    rys_client *client = rys_client_open_v1((uint16_t)port);
    if (!client) return 2;
    rys_response_v1 response = {0};
    rys_http_result result = rys_client_query_page_v1(client, RYS_OFFERS, "PRL", "positive", 10,
                                                      (unsigned)offset, &response);
    if (response.size) fwrite(response.json, 1, response.size, stdout);
    if (result != RYS_HTTP_OK) fprintf(stderr, "Scanner request failed (result %d, HTTP %ld)\n",
                                        result, response.http_status);
    rys_response_free_v1(&response);
    rys_client_close_v1(client);
    return result == RYS_HTTP_OK ? 0 : 1;
}
