CC ?= clang
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -pedantic -O2
CPPFLAGS ?= -Iinclude
BUILD_DIR ?= build

.PHONY: test negative clean

test: $(BUILD_DIR)/test_pool
	$(BUILD_DIR)/test_pool

$(BUILD_DIR)/test_pool: src/memory_pool.c tests/test_pool.c include/memory_pool.h
	mkdir -p $(BUILD_DIR)
	$(CC) $(CPPFLAGS) $(CFLAGS) -pthread src/memory_pool.c tests/test_pool.c -o $@

negative:
	./tests/negative_gate.sh

clean:
	rm -rf $(BUILD_DIR)
