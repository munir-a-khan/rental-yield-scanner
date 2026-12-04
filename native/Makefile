CC ?= cc
AR ?= ar
CFLAGS ?= -O2
FPFLAGS ?= -ffp-contract=off
PREFIX ?= /usr/local
BUILD ?= build
ifeq ($(shell uname -s),Darwin)
SHARED = $(BUILD)/librysquote.dylib
SHFLAGS = -dynamiclib -Wl,-install_name,@rpath/librysquote.dylib
else
SHARED = $(BUILD)/librysquote.so
SHFLAGS = -shared -Wl,-soname,librysquote.so
endif

.PHONY: all test install
all: $(BUILD)/librysquote.a $(SHARED)

$(BUILD):
	mkdir -p "$@"

$(BUILD)/rys_quote.o: src/rys_quote.c include/rys_quote.h | $(BUILD)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(FPFLAGS) -std=c11 -fPIC -Iinclude -c "$<" -o "$@"

$(BUILD)/librysquote.a: $(BUILD)/rys_quote.o
	$(AR) rcs "$@" "$<"

$(SHARED): $(BUILD)/rys_quote.o
	$(CC) $(LDFLAGS) $(SHFLAGS) "$<" -o "$@"

$(BUILD)/consumer: tests/consumer.c $(BUILD)/librysquote.a
	$(CC) $(CPPFLAGS) $(CFLAGS) -std=c11 -Iinclude "$<" $(BUILD)/librysquote.a $(LDFLAGS) -o "$@"

test: all $(BUILD)/consumer
	"$(BUILD)/consumer"

install: all
	install -d "$(DESTDIR)$(PREFIX)/include" "$(DESTDIR)$(PREFIX)/lib"
	install -m 644 include/rys_quote.h "$(DESTDIR)$(PREFIX)/include/"
	install -m 644 "$(BUILD)/librysquote.a" "$(DESTDIR)$(PREFIX)/lib/"
	install -m 755 "$(SHARED)" "$(DESTDIR)$(PREFIX)/lib/"
