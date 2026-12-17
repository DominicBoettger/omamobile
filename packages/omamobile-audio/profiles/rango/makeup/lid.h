// SPDX-License-Identifier: MIT
#include <stdatomic.h>
#include <stdbool.h>
#ifndef RENDER
#include <pthread.h>
#include <errno.h>
#include <systemd/sd-bus.h>
#include <poll.h>
#include <unistd.h>
#include <sys/eventfd.h>
#endif

_Static_assert(ATOMIC_BOOL_LOCK_FREE == 2, "audio callback needs lock-free bool");
struct lid {
    atomic_bool closed;
#ifndef RENDER
    pthread_t thread;
    int stop;
#endif
};

#ifndef RENDER
// WirePlumber owns the instance. Never open a bus or wait in the RT path.
static void *read_lid(void *arg)
{
    struct lid *l = arg;
    struct pollfd fd = {.fd = l->stop, .events = POLLIN};
    sd_bus *bus = NULL;
    for (;;) {
        int value = 0;
        if (!bus && sd_bus_open_system(&bus) >= 0)
            sd_bus_set_method_call_timeout(bus, 150000);
        if (!bus || sd_bus_get_property_trivial(
                        bus, "org.freedesktop.login1", "/org/freedesktop/login1",
                        "org.freedesktop.login1.Manager", "LidClosed", NULL, 'b', &value) < 0) {
            bus = sd_bus_close_unref(bus);
            value = 0;
        }
        atomic_store(&l->closed, value != 0);
        int rc;
        do {
            rc = poll(&fd, 1, bus ? 150 : 1000);
        } while (rc < 0 && errno == EINTR);
        if (rc != 0)
            break;
    }
    sd_bus_close_unref(bus);
    return NULL;
}
#endif

static bool lid_init(struct lid *l)
{
    atomic_init(&l->closed, false);
#ifndef RENDER
    l->stop = eventfd(0, EFD_CLOEXEC | EFD_NONBLOCK);
    if (l->stop < 0)
        return false;
    if (pthread_create(&l->thread, NULL, read_lid, l)) {
        close(l->stop);
        return false;
    }
#endif
    return true;
}

static void lid_clear(struct lid *l)
{
#ifndef RENDER
    while (eventfd_write(l->stop, 1) < 0 && errno == EINTR) {
    }
    pthread_join(l->thread, NULL);
    close(l->stop);
#else
    (void)l;
#endif
}
