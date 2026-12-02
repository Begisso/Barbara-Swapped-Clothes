import zipfile, sys, os
D, ROOT = sys.argv[1], sys.argv[2]
names = []
for f in sorted(os.listdir(D)):
    if f.endswith('.zip'):
        with zipfile.ZipFile(os.path.join(D, f)) as z:
            bad = z.testzip()
            names += z.namelist()
            print(f, 'entries', len(z.namelist()), 'bad', bad, 'sample', z.namelist()[0], flush=True)
want = sorted('Barbara-Swapped-Clothes/' + os.path.relpath(os.path.join(d, x), ROOT).replace('\\', '/')
              for d, _, fs in os.walk(ROOT) for x in fs)
print('all files present once:', sorted(names) == want, len(names), len(want))
