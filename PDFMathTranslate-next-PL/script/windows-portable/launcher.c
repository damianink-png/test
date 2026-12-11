#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <wchar.h>

static int show_error(const wchar_t *message)
{
    MessageBoxW(NULL, message, L"PDFMathTranslate Next", MB_OK | MB_ICONERROR);
    return 1;
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR arguments, int show)
{
    wchar_t folder[MAX_PATH];
    wchar_t python[MAX_PATH];
    wchar_t command[MAX_PATH * 2 + 64];
    const wchar_t *launcher = L"Uruchom PDFMathTranslate.pyw";

    (void)instance;
    (void)previous;
    (void)arguments;
    (void)show;

    DWORD length = GetModuleFileNameW(NULL, folder, ARRAYSIZE(folder));
    if (!length || length >= ARRAYSIZE(folder)) {
        return show_error(L"Rozpakuj ZIP do katalogu o krótszej ścieżce i spróbuj ponownie.");
    }
    wchar_t *filename = wcsrchr(folder, L'\\');
    if (!filename) {
        return show_error(L"Nie udało się odczytać lokalizacji programu.");
    }
    filename[1] = L'\0';

    if (wcslen(folder) + wcslen(L"runtime\\pythonw.exe") >= ARRAYSIZE(python)) {
        return show_error(L"Rozpakuj ZIP do katalogu o krótszej ścieżce i spróbuj ponownie.");
    }
    swprintf_s(python, ARRAYSIZE(python), L"%lsruntime\\pythonw.exe", folder);

    if (GetFileAttributesW(python) == INVALID_FILE_ATTRIBUTES) {
        return show_error(L"Rozpakuj cały ZIP. Katalog runtime powinien być obok pliku EXE.");
    }

    // The full interpreter path and the explicit working directory keep this independent of PATH.
    swprintf_s(command, ARRAYSIZE(command), L"\"%ls\" -I -X utf8 \"%ls\"", python, launcher);
    STARTUPINFOW startup = {0};
    PROCESS_INFORMATION process = {0};
    startup.cb = sizeof(startup);
    if (!CreateProcessW(python, command, NULL, NULL, FALSE, CREATE_NO_WINDOW,
                        NULL, folder, &startup, &process)) {
        wchar_t message[220];
        swprintf_s(message, ARRAYSIZE(message),
                   L"Nie udało się uruchomić programu. Kod błędu Windows: %lu.", GetLastError());
        return show_error(message);
    }

    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return 0;
}
