CC = arm-none-eabi-gcc
CFLAGS = -mcpu=cortex-m3 -mthumb -Os -Wall -Wextra -Werror -ffreestanding -nostdlib
all: build/radio.bin

build/radio.bin: firmware/radio.c firmware/ram.ld
	mkdir -p build
	$(CC) $(CFLAGS) -Wl,-T,firmware/ram.ld,--build-id=none $< -o build/radio.elf
	arm-none-eabi-objcopy -O binary -j .text build/radio.elf $@

test: all
	python3 tests/test_codec.py

WEB_REV = 6995ed78915a034be54be68abf986d608d7624c4
web: all
	git init -q build/esp-web-sdr
	git -C build/esp-web-sdr fetch --depth=1 https://github.com/ESPARGOS/esp-web-sdr.git $(WEB_REV)
	git -C build/esp-web-sdr checkout -q --detach $(WEB_REV)

.PHONY: all test web
