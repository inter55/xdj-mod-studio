import os, sys
p = os.path.expanduser('~/Downloads/ref/cdj-qemu-spike/qemu-src/hw/sh4/cdj/c6x/meson.build')
b = p + '.orig-pgo'
if not os.path.exists(b):
    open(b, 'w').write(open(p).read())
s = open(b).read()
fast = ("'-O3', '-mcpu=apple-m1', '-ftrivial-auto-var-init=uninitialized', '-fzero-call-used-regs=skip', "
        "'-fno-stack-protector', ")
prof = os.path.expanduser('~/qemu-build-fast/c6x.profdata')
mode = sys.argv[1]
extra = {"plain": "", "gen": "'-fprofile-instr-generate', ",
         "use": f"'-fprofile-instr-use={prof}', '-Wno-profile-instr-unprofiled', '-Wno-profile-instr-out-of-date', "}[mode]
a = "c_args: ['-O3', '-march=native', "
assert s.count(a) == 1
s = s.replace(a, "c_args: [" + fast + extra)
if mode == "gen":
    a = "if_true: declare_dependency(link_whole: cdjc6x))"
    assert s.count(a) == 1
    s = s.replace(a, "if_true: declare_dependency(link_whole: cdjc6x, link_args: ['-fprofile-instr-generate']))")
open(p, 'w').write(s)
