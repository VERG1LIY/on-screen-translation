/* Windows x64, no CRT. The exe also contains the Python zip application. */
typedef unsigned short W;
typedef unsigned int D;
typedef void *H;
extern D GetModuleFileNameW(H, W*, D);
extern D GetEnvironmentVariableW(const W*, W*, D);
extern D GetFileAttributesW(const W*);
extern int CreateProcessW(const W*,W*,H,H,int,D,H,const W*,H,H);
extern int CloseHandle(H);
extern int MessageBoxW(H,const W*,const W*,D);
extern void ExitProcess(D);

#define CAP 32768
static W path[CAP], python[CAP], command[CAP];
static struct {D size; D pad[25];} startup;
static struct {H process, thread; D pid, tid;} child;

static int append(W *dst, const W *src) {
    D n = 0;
    while (dst[n]) n++;
    while (*src && n < CAP - 1) dst[n++] = *src++;
    dst[n] = 0;
    return !*src;
}

static int launch(const W *base, const W *relative) {
    if (base) {
        python[0] = 0;
        if (!append(python, base)) return 0;
    }
    if (!append(python, relative) || GetFileAttributesW(python) == 0xffffffffu) return 0;
    command[0] = 0;
    if (!append(command,L"\"") || !append(command,python) ||
        !append(command,L"\" -I -B -S \"") || !append(command,path) ||
        !append(command,L"Start-CS2.exe\"")) return 0;
    startup.size = sizeof(startup);
    if (!CreateProcessW(python,command,0,0,0,0,0,path,&startup,&child)) return 0;
    CloseHandle(child.thread);
    CloseHandle(child.process);
    return 1;
}

void start(void) {
    D n = GetModuleFileNameW(0,path,CAP);
    if (n && n < CAP) {
        while (n && path[n-1] != '\\') n--;
        path[n] = 0;
        if (launch(path,L"..\\.local\\pc-server\\venv\\Scripts\\pythonw.exe") ||
            launch(path,L"..\\.local\\cs2\\venv\\Scripts\\pythonw.exe")) {
            ExitProcess(0);
            return;
        }
        n = GetEnvironmentVariableW(L"OST_TOOLS_DIR",python,CAP);
        if (n && n < CAP && python[1] == ':' && python[2] == '\\' &&
                launch(0,L"\\venv\\Scripts\\pythonw.exe")) {
            ExitProcess(0);
            return;
        }
    }
    MessageBoxW(0,L"Запустите Install-CS2.cmd из распакованной папки pc-server и повторите запуск.",
                L"OST CS2",16);
    ExitProcess(1);
}
