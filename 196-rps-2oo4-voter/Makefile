CC ?= cc
CFLAGS ?= -std=c99 -Wall -Wextra -Werror -pedantic -O2

.PHONY: all test negative-gate clean

all: test_rps_2oo4

test_rps_2oo4: rps_2oo4.c rps_2oo4.h test_rps_2oo4.c
	$(CC) $(CFLAGS) rps_2oo4.c test_rps_2oo4.c -o $@

test: test_rps_2oo4
	./test_rps_2oo4

negative-gate:
	python3 scripts/negative_gate.py

clean:
	rm -f test_rps_2oo4
