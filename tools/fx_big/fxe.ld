ENTRY(fxe_pull)
SECTIONS {
  . = 0xC1F40000;
  .text : { KEEP(*(.text.fxe_pull)) KEEP(*(.text.fxe_rs)) *(.text*) }
  .rodata : { *(.rodata*) *(.const*) }
  code_end = .;
  . = 0xC1F44000;
  ENG = .;
  /DISCARD/ : { *(.data*) *(.bss*) *(.neardata*) *(.fardata*) *(.comment) *(.c6xabi.*) }
}
