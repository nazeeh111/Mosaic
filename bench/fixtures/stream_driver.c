/* Offline command harness included in a private build of the pinned Redis source.
 * The small test vocabulary uses tab-separated ASCII arguments. Redis provides
 * its normal command implementations and serializes the responses as RESP. */
extern client *moduleAllocTempClient(void);
extern void moduleReleaseTempClient(client *);

static int mosaicStreamChecks(void) {
    char line[1024];
    while (fgets(line, sizeof(line), stdin) != NULL) {
        if (!strchr(line, '\n')) return 21;
        char *fields[24];
        int count = 0;
        char *state = NULL;
        for (char *word = strtok_r(line, "\t\r\n", &state); word;
             word = strtok_r(NULL, "\t\r\n", &state)) {
            if (count == 24) return 22;
            fields[count++] = word;
        }
        if (!count) return 23;
        const char *commands[] = {"PING", "DEL", "XGROUP", "XADD", "XREADGROUP", "XDEL", "XINFO"};
        size_t i = 0;
        while (i < sizeof(commands)/sizeof(commands[0]) && strcmp(commands[i], fields[0])) ++i;
        if (i == sizeof(commands)/sizeof(commands[0])) return 24;

        client *c = moduleAllocTempClient();
        c->argv = zrealloc(c->argv, sizeof(robj *) * count);
        c->argv_len = c->argc = count;
        c->argv_len_sum = 0;
        for (int j = 0; j < count; ++j) {
            size_t len = strlen(fields[j]);
            c->argv[j] = createStringObject(fields[j], len);
            c->argv_len_sum += len;
        }
        c->cmd = c->lastcmd = c->realcmd = lookupCommand(c->argv, count);
        if (!c->cmd || !commandCheckArity(c, NULL)) return 25;
        call(c, CMD_CALL_NONE);
        if (c->flags & CLIENT_BLOCKED) return 26;
        if (c->bufpos) fwrite(c->buf, 1, c->bufpos, stdout);
        while (listLength(c->reply)) {
            listNode *node = listFirst(c->reply);
            clientReplyBlock *part = listNodeValue(node);
            if (!part) return 27;
            fwrite(part->buf, 1, part->used, stdout);
            listDelNode(c->reply, node);
        }
        if (fflush(stdout)) return 28;
        moduleReleaseTempClient(c);
    }
    return ferror(stdin) ? 29 : 0;
}
