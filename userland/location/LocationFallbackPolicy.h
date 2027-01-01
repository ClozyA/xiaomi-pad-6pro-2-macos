/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#pragma once

#include <math.h>
#include <stdbool.h>

typedef struct {
    bool enabled;
    double latitude, longitude, accuracy, timeout, refresh;
} LocationConfig;

static inline bool locationEnabled(bool missing, bool readable, bool hasFlag, bool flagIsTrue)
{
    return missing || (readable && (!hasFlag || flagIsTrue));
}

/* Missing or wrongly typed numbers arrive as NaN. Bound timer values before
 * converting to nanoseconds and avoid a tight loop on tiny intervals. */
static inline LocationConfig locationConfig(bool enabled, double lat, double lon, double accuracy,
                                            double timeout, double refresh)
{
    return (LocationConfig){
        enabled,
        fabs(lat) <= 90 ? lat : 39.9042,
        fabs(lon) <= 180 ? lon : 116.4074,
        isfinite(accuracy) && accuracy > 0 ? accuracy : 100.0,
        timeout >= 0.1 && timeout <= 3600 ? timeout : 8.0,
        refresh >= 1 && refresh <= 86400 ? refresh : 60.0,
    };
}

static inline bool locationChanged(LocationConfig a, LocationConfig b)
{
    return a.enabled != b.enabled || a.latitude != b.latitude || a.longitude != b.longitude ||
           a.accuracy != b.accuracy || a.timeout != b.timeout || a.refresh != b.refresh;
}

static inline bool realFix(double lat, double lon, double accuracy, double age, bool simulated)
{
    return !simulated && fabs(lat) <= 90 && fabs(lon) <= 180 && isfinite(accuracy) &&
           accuracy >= 0 && age >= -1 && age <= 15;
}

typedef enum { LocationOff, LocationProbe, LocationReal, LocationFixed } LocationState;
typedef enum { Reload, Fix, Failure, Timer } LocationEvent;

/* A real fix is checked again after half an hour. Never interrupt a fixed
 * location for a timer tick. Only a reload starts another probe there. */
static inline LocationState locationNext(LocationState state, LocationEvent event, bool enabled)
{
    if (!enabled) return LocationOff;
    if (event == Reload || (state == LocationReal && event == Timer)) return LocationProbe;
    if (state == LocationProbe) return event == Fix ? LocationReal : LocationFixed;
    return state;
}

static inline double locationDelay(LocationState state, LocationConfig config)
{
    switch (state) {
    case LocationProbe: return config.timeout;
    case LocationReal: return 1800;
    case LocationFixed: return config.refresh;
    case LocationOff: return 0;
    }
    return 0;
}
