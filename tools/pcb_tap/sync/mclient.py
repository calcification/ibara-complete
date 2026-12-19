"""Client for mame_server.lua."""
import os, subprocess, tempfile, numpy as np
S = os.environ['PCBSYNC']  # work dir holding ext/mame/cv1k, ibara_rom/, pcbcap/cap.mp4

# ibarao keeps its game data 0x30 bytes above ibara's (seed 0x0C1F61A8, pass counter 0x0C2862C8, ...)
RAM_SHIFT = {'ibarao': 0x30}

class Mame:
    def __init__(self, workdir, start=2300):
        workdir = os.path.abspath(workdir)
        os.makedirs(workdir, exist_ok=True)
        for d in ('nv', 'cfg', 'sta', 'snap'): os.makedirs(f'{workdir}/{d}', exist_ok=True)
        self.cmd, self.res = f'{workdir}/cmd.fifo', f'{workdir}/res.fifo'
        for p in (self.cmd, self.res):
            if os.path.exists(p): os.unlink(p)
            os.mkfifo(p)
        system = os.environ.get('MAME_SYSTEM', 'ibarao')  # the board in session 1 runs ibarao (the 2005 program)
        env = dict(os.environ, CMD=self.cmd, RES=self.res, START=str(start))
        env.setdefault('RAM_SHIFT', str(RAM_SHIFT.get(system, 0)))
        self.ram_shift = int(env['RAM_SHIFT'])
        self.p = subprocess.Popen([f'{S}/ext/mame/cv1k', system, '-rompath', f'{S}/ibara_rom', '-nothrottle',
            '-video', 'none', '-sound', 'none', '-skip_gameinfo', '-noreadconfig', '-cfg_directory', 'cfg',
            '-nvram_directory', 'nv', '-nonvram_save', '-state_directory', 'sta', '-snapshot_directory', 'snap',
            '-autoboot_delay', '0'] + os.environ.get('MAME_ARGS', '').split() + ['-autoboot_script', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mame_server.lua')],
            cwd=workdir, env=env, stdout=open(f'{workdir}/mame.log', 'w'), stderr=subprocess.STDOUT)
        self.w = open(self.cmd, 'w'); self.r = open(self.res, 'r')
        self.grabpath = f'{workdir}/grab.raw'
        self.state = self._read()

    def _read(self):
        l = self.r.readline().split()
        assert l and l[0] == 'P', l
        return tuple(int(x) for x in l[1:])  # pc tick refresh x y score camera

    def send(self, s): self.w.write(s + '\n'); self.w.flush()

    def step(self, bits):
        """set inputs for the next pass and run to the next pass boundary"""
        self.send(f'I {bits:x}'); self.send('C'); self.state = self._read(); return self.state

    def save(self, name): self.send(f'S {name}')

    def load(self, name): self.send(f'L {name}'); self.state = self._read(); return self.state

    def bsave(self, name): self.send(f'B {name}')

    def bload(self, name): self.send(f'R {name}'); self.state = self._read(); return self.state

    def grab(self):
        self.send(f'G {self.grabpath}')
        l = self.r.readline().split(); w, h = int(l[1]), int(l[2])
        a = np.fromfile(self.grabpath, np.uint8).reshape(h, w, 4).astype(np.float32)
        g = 0.114 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.299 * a[:, :, 2]  # BGRA
        return g

    def mem(self, addr, n):
        self.send(f'M {addr:x} {n}'); l = self.r.readline().split()
        assert l[0] == 'M', l
        return bytes.fromhex(l[1])

    def poke(self, addr, data): self.send(f'W {addr:x} {bytes(data).hex()}')

    def dbg(self, cmd): self.send(f'X {cmd}')

    def quit(self):
        try: self.send('Q')
        except BrokenPipeError: pass
        self.p.wait(timeout=30)
