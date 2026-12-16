// AppKit selects its appearance from the main executable's linked SDK.
#include <dlfcn.h>
#include <stdio.h>

int main(int argc, char **argv) {
    if (argc < 3) {
        fprintf(stderr, "Expected a Python library and interpreter path.\n");
        return 1;
    }
    void *python = dlopen(argv[1], RTLD_NOW | RTLD_GLOBAL);
    if (!python) {
        fprintf(stderr, "Cannot load Python: %s\n", dlerror());
        return 1;
    }
    int (*python_main)(int, char **) = dlsym(python, "Py_BytesMain");
    if (!python_main) {
        fprintf(stderr, "Cannot find Py_BytesMain: %s\n", dlerror());
        return 1;
    }
    // Keep the virtual environment's interpreter as argv[0] for HUI subprocesses.
    return python_main(argc - 2, argv + 2);
}
