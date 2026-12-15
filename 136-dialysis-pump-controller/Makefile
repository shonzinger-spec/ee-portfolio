CC ?= cc
CFLAGS ?= -std=c11 -O2 -Wall -Wextra -Werror -Wconversion -Wshadow -pedantic
BUILD := build
SRC := src/pump_controller.c
TEST := tests/test_pump_controller.c

.PHONY: all test sanitize clean
all: $(BUILD)/test_pump_controller

$(BUILD):
	mkdir -p $(BUILD)

$(BUILD)/test_pump_controller: $(SRC) $(TEST) include/pump_controller.h | $(BUILD)
	$(CC) $(CFLAGS) -Iinclude $(SRC) $(TEST) -o $@

test: $(BUILD)/test_pump_controller
	./$(BUILD)/test_pump_controller

sanitize: | $(BUILD)
	$(CC) -std=c11 -O1 -g -Wall -Wextra -Werror -Wconversion -Wshadow -pedantic \
		-fsanitize=address,undefined -fno-omit-frame-pointer -Iinclude $(SRC) $(TEST) -o $(BUILD)/test_pump_controller_san
	./$(BUILD)/test_pump_controller_san

clean:
	rm -rf $(BUILD)
