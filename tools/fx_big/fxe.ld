ENTRY(fxe_pull)
SECTIONS {
  . = 0xC1F40000;
  .text : { *(.text.fxe_pull) *(.text*) }
  .rodata : { *(.rodata*) *(.const*) }
  code_end = .;
  . = 0xC1F44000;
  ENG = .;
  /DISCARD/ : { *(.data*) *(.bss*) *(.neardata*) *(.fardata*) *(.comment) *(.c6xabi.*) }
}
