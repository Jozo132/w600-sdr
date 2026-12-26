ENTRY(run)
SECTIONS {
  .text 0x20044000 : { *(.entry) *(.text*) *(.rodata*) }
  .data : { *(.data*) *(.bss*) *(COMMON) }
  ASSERT(SIZEOF(.text) <= 4096, "oversize SRAM image")
  ASSERT(SIZEOF(.data) == 0, "use the stack for mutable state")
}
