CC ?= cc
CFLAGS ?= -std=c11 -O2 -Wall -Wextra -Werror -pedantic
CPPFLAGS ?= -Isrc
BUILD_DIR := build
CORE := src/equalizer.c

.PHONY: all test demo validate clean
all: $(BUILD_DIR)/equalizer_demo

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

$(BUILD_DIR)/equalizer_demo: $(CORE) src/main.c src/equalizer.h | $(BUILD_DIR)
	$(CC) $(CFLAGS) $(CPPFLAGS) $(CORE) src/main.c -o $@

$(BUILD_DIR)/test_equalizer: $(CORE) tests/test_equalizer.c src/equalizer.h | $(BUILD_DIR)
	$(CC) $(CFLAGS) $(CPPFLAGS) $(CORE) tests/test_equalizer.c -o $@

test: $(BUILD_DIR)/test_equalizer
	./$(BUILD_DIR)/test_equalizer

demo: $(BUILD_DIR)/equalizer_demo
	./$(BUILD_DIR)/equalizer_demo > docs/response.csv
	python3 tools/plot_response.py docs/response.csv docs/response.png

validate: test demo

clean:
	rm -rf $(BUILD_DIR) docs/response.csv docs/response.png
