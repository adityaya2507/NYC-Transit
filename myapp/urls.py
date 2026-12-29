from django.urls import path

from . import middleware
from . import nycferry
from . import walking
from . import places_api
from . import bustime
from . import feedback
from . import account, arrivals, favorites, geocode, lines, map_data, planned, push, reliability, stations, trains, transit, views
from . import citibike
from . import bikeplan

urlpatterns = [
    path("", views.home, name="home"),
    path("plan/", views.plan_page, name="plan"),
    path("profile/", views.profile_page, name="profile"),
    path("lines/", lines.lines_page, name="line-status"),
    path("lines/planned/", lines.planned_page, name="planned"),
    path("lines/compare/", lines.compare_page, name="line-compare"),
    path("lines/<str:route>/", lines.line_page, name="line-page"),
    path("stations/", views.stations_page, name="station-status"),
    path("map/", views.map_page, name="map"),
    path("stops/", views.stops_page, name="stops"),
    path("station/<str:station_id>/", views.station_page, name="station"),
    path("sw.js", views.service_worker, name="service-worker"),
    path("manifest.webmanifest", views.manifest, name="manifest"),
    path("api/stations/", stations.stations_api, name="stations"),
    path("api/map/", map_data.map_api, name="map-data"),
    path("api/trip/", transit.trip_api, name="trip"),
    path("api/geocode/", geocode.geocode_api, name="geocode"),
    path("api/walk/", walking.walk_api, name="walk"),
    path("api/reverse/", places_api.reverse_api, name="reverse"),
    path("api/nearby/", places_api.nearby_api, name="nearby"),
    path("api/bus-arrivals/", bustime.bus_arrivals_api, name="bus_arrivals"),
    path("api/buses/", bustime.buses_api, name="buses"),
    path("api/bus/<str:vehicle_id>/", bustime.bus_api, name="bus"),
    path("api/bus-stops/", bustime.bus_stops_api, name="bus_stops"),
    path("api/entrances/", places_api.entrances_api, name="entrances"),
    path("api/line/<str:route>/", transit.line_api, name="line"),
    path("api/exits/<str:station_id>/", transit.exits_api, name="exits"),
    path("api/arrivals/", arrivals.arrivals_api, name="arrivals"),
    path("api/trains/", trains.trains_api, name="trains"),
    path("api/health/", views.health_api, name="health"),
    path("api/reliability/", reliability.reliability_api, name="reliability"),
    path("api/lines/compare/", lines.compare_api, name="line-compare-api"),
    path("api/lines/<str:route>/", lines.line_api, name="line-detail"),
    path("api/lines/<str:route>/live/", lines.live_api, name="line-live"),
    path("api/lines/<str:route>/board/", lines.board_api, name="line-board"),
    path("api/lines/<str:route>/analytics/", lines.analytics_api, name="line-analytics"),
    path("api/planned/", planned.planned_api, name="planned-calendar"),
    path("api/csp-report/", middleware.csp_report, name="csp-report"),
    path("api/alerts/", views.alerts_api, name="alerts"),
    path("api/status/", views.status_api, name="status"),
    path("api/elevators/", views.elevators_api, name="elevators"),
    path("api/citibike/", citibike.citibike_api, name="citibike"),
    path("api/bike-trip/", bikeplan.bike_trip_api, name="bike_trip"),
    path("api/favorites/", favorites.favorites_api, name="favorites"),
    path("api/favorites/<int:favorite_id>/", favorites.favorite_detail_api, name="favorite-detail"),
    path("api/push/key/", push.push_key_api, name="push-key"),
    path("api/push/subscriptions/", push.push_subscriptions_api, name="push-subscriptions"),
    path("api/push/run/", push.push_run_api, name="push-run"),
    path("api/me/", account.me_api, name="me"),
    path("api/feedback/", feedback.feedback_api, name="feedback"),
    path("api/event/", feedback.event_api, name="event"),
    path("ops/metrics/", feedback.metrics_page, name="ops-metrics"),
    path("api/nycferry/", nycferry.map_api, name="nycferry"),  # IN-06 stage 3
]
