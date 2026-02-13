from django.shortcuts import render, redirect

from weather_api.services import (
    WeatherService,
    CityNotFoundException,
    ApiConnectionException,
)


def index(request):
    """Renders the home page."""
    return render(request, "weather_api/home.html")


def result(request):
    """
    Handles weather search and displays forecast results.
    Processes POST requests with city name and returns forecast data.
    """
    if request.method != "POST":
        return redirect('home')
    
    city_name = request.POST.get("city", "").lower().strip()
    
    if not city_name:
        return redirect('home')
    
    weather_service = WeatherService()
    
    try:
        forecast_result = weather_service.get_weekly_forecast(city_name)
        context = weather_service.build_template_context(forecast_result)
    except CityNotFoundException:
        context = {"city_name": "Not Found, Check your spelling..."}
    except ApiConnectionException:
        context = {"city_name": "Unable to connect to weather service. Please try again."}
    
    return render(request, "weather_api/results.html", context)


def weekly_forecast(request):
    """
    Dedicated endpoint for weekly forecast view.
    Provides extended 7-day forecast with daily aggregated data.
    """
    if request.method != "POST":
        return redirect('home')
    
    city_name = request.POST.get("city", "").lower().strip()
    
    if not city_name:
        return redirect('home')
    
    weather_service = WeatherService()
    
    try:
        forecast_result = weather_service.get_weekly_forecast(city_name)
        context = weather_service.build_template_context(forecast_result)
    except CityNotFoundException:
        context = {"city_name": "Not Found, Check your spelling..."}
    except ApiConnectionException:
        context = {"city_name": "Unable to connect to weather service. Please try again."}
    
    return render(request, "weather_api/weekly.html", context)


def daily_detail(request, city, date):
    """
    Displays detailed hourly forecast for a specific date.
    
    Args:
        city: City name from URL.
        date: Date string in YYYY-MM-DD format.
    """
    weather_service = WeatherService()
    
    try:
        city_info = weather_service.get_city_info(city)
        daily = weather_service.get_daily_detail(city, date)
        
        if daily is None:
            context = {"city_name": f"No forecast available for {date}"}
        else:
            context = weather_service.build_daily_detail_context(
                city_info["city_name"],
                city_info["city_country"],
                daily
            )
            context["city_query"] = city  # For back link
    except CityNotFoundException:
        context = {"city_name": "Not Found, Check your spelling..."}
    except ApiConnectionException:
        context = {"city_name": "Unable to connect to weather service. Please try again."}
    
    return render(request, "weather_api/daily_detail.html", context)
