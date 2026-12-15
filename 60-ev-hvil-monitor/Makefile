CC ?= cc
CFLAGS ?= -std=c11 -O2 -Wall -Wextra -Werror -pedantic
CPPFLAGS ?= -Iinclude

.PHONY: test sim clean

test: build/test_hvil
	./build/test_hvil

sim: build/hvil_sim
	./build/hvil_sim > output/hvil_sim.csv

build/test_hvil: src/hvil_monitor.c tests/test_hvil.c include/hvil_monitor.h
	mkdir -p build
	$(CC) $(CFLAGS) $(CPPFLAGS) src/hvil_monitor.c tests/test_hvil.c -o $@

build/hvil_sim: src/hvil_monitor.c sim/hvil_sim.c include/hvil_monitor.h
	mkdir -p build
	$(CC) $(CFLAGS) $(CPPFLAGS) src/hvil_monitor.c sim/hvil_sim.c -o $@

clean:
	rm -rf build
