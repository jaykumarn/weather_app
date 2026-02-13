"""
Weather Service Layer - Encapsulates business logic for weather data processing.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Dict, Any
import math
import requests

from weather_api.key import api_key


class WeatherApiException(Exception):
    """Base exception for weather API errors."""
    pass


class CityNotFoundException(WeatherApiException):
    """Raised when the requested city is not found."""
    pass


class ApiConnectionException(WeatherApiException):
    """Raised when connection to weather API fails."""
    pass


@dataclass
class HourlyForecast:
    """Data Transfer Object representing a single 3-hour forecast entry."""
    time: str
    temp: int
    temp_min: int
    temp_max: int
    icon: str
    description: str
    humidity: int
    wind_speed: float
    wind_degree: int
    clouds: int
    pressure: int


@dataclass
class DailyForecast:
    """Data Transfer Object representing a single day's forecast."""
    date: str
    day_name: str
    temp_min: int
    temp_max: int
    icon: str
    description: str
    humidity: int
    wind_speed: float
    hourly: List['HourlyForecast'] = None
    
    def __post_init__(self):
        if self.hourly is None:
            self.hourly = []


@dataclass
class CurrentWeather:
    """Data Transfer Object representing current weather conditions."""
    city_name: str
    country: str
    date: str
    temp: int
    icon: str
    cloud: int
    wind: float
    degree: int
    status: str
    pressure: int
    humidity: int
    sea_level: int


@dataclass
class WeeklyForecastResult:
    """Data Transfer Object containing complete forecast data."""
    current: CurrentWeather
    daily_forecasts: List[DailyForecast]


class TemperatureConverter:
    """Strategy for temperature conversion from Kelvin."""
    
    @staticmethod
    def kelvin_to_celsius(kelvin: float) -> int:
        return round(kelvin - 273.15)
    
    @staticmethod
    def kelvin_to_celsius_floor(kelvin: float) -> int:
        return math.floor(kelvin - 273.15)
    
    @staticmethod
    def kelvin_to_celsius_ceil(kelvin: float) -> int:
        return math.ceil(kelvin - 273.15)


class WeatherApiClient:
    """
    Repository-style client for OpenWeatherMap API.
    Handles all external API communication.
    """
    
    BASE_URL = "http://api.openweathermap.org/data/2.5"
    
    def __init__(self, api_key: str):
        self._api_key = api_key
    
    def get_forecast(self, city_name: str) -> Dict[str, Any]:
        """
        Fetches 5-day/3-hour forecast data from OpenWeatherMap API.
        
        Args:
            city_name: Name of the city to fetch forecast for.
            
        Returns:
            Raw JSON response from the API.
            
        Raises:
            CityNotFoundException: If the city is not found.
            ApiConnectionException: If connection fails.
        """
        url = f"{self.BASE_URL}/forecast?q={city_name}&appid={self._api_key}"
        
        try:
            response = requests.get(url, timeout=10)
            data = response.json()
            
            if response.status_code == 404 or data.get("cod") == "404":
                raise CityNotFoundException(f"City '{city_name}' not found")
            
            if response.status_code != 200:
                raise ApiConnectionException(f"API returned status {response.status_code}")
            
            return data
        except requests.RequestException as e:
            raise ApiConnectionException(f"Failed to connect to weather API: {e}")


class ForecastAggregator:
    """
    Aggregates 3-hour forecast data into daily forecasts.
    Implements the Strategy pattern for different aggregation methods.
    """
    
    @staticmethod
    def aggregate_to_daily(forecast_list: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
        """
        Groups 3-hour forecasts by date.
        
        Args:
            forecast_list: List of 3-hour forecast entries.
            
        Returns:
            Dictionary mapping date strings to list of forecasts for that day.
        """
        daily_data: Dict[str, List[Dict[str, Any]]] = {}
        
        for entry in forecast_list:
            dt_txt = entry.get("dt_txt", "")
            date_str = dt_txt.split(" ")[0] if dt_txt else ""
            
            if date_str:
                if date_str not in daily_data:
                    daily_data[date_str] = []
                daily_data[date_str].append(entry)
        
        return daily_data
    
    @staticmethod
    def build_hourly_forecast(entry: Dict[str, Any]) -> HourlyForecast:
        """
        Builds an HourlyForecast DTO from a raw API entry.
        
        Args:
            entry: Raw 3-hour forecast entry from API.
            
        Returns:
            HourlyForecast DTO.
        """
        main = entry.get("main", {})
        weather = entry.get("weather", [{}])[0]
        wind = entry.get("wind", {})
        clouds = entry.get("clouds", {})
        dt_txt = entry.get("dt_txt", "")
        time_str = dt_txt.split(" ")[1][:5] if " " in dt_txt else ""
        
        return HourlyForecast(
            time=time_str,
            temp=TemperatureConverter.kelvin_to_celsius(main.get("temp", 273.15)),
            temp_min=TemperatureConverter.kelvin_to_celsius_floor(main.get("temp_min", 273.15)),
            temp_max=TemperatureConverter.kelvin_to_celsius_ceil(main.get("temp_max", 273.15)),
            icon=weather.get("icon", "01d"),
            description=weather.get("description", ""),
            humidity=main.get("humidity", 0),
            wind_speed=wind.get("speed", 0),
            wind_degree=wind.get("deg", 0),
            clouds=clouds.get("all", 0),
            pressure=main.get("pressure", 0)
        )
    
    @staticmethod
    def calculate_daily_summary(date_str: str, entries: List[Dict[str, Any]], include_hourly: bool = True) -> DailyForecast:
        """
        Calculates summary statistics for a single day.
        
        Args:
            date_str: The date string (YYYY-MM-DD).
            entries: List of 3-hour forecasts for this day.
            include_hourly: Whether to include hourly breakdown.
            
        Returns:
            DailyForecast with aggregated data.
        """
        temps_min = []
        temps_max = []
        humidities = []
        wind_speeds = []
        icons = []
        descriptions = []
        hourly_forecasts = []
        
        for entry in entries:
            main = entry.get("main", {})
            weather = entry.get("weather", [{}])[0]
            wind = entry.get("wind", {})
            
            temps_min.append(main.get("temp_min", 273.15))
            temps_max.append(main.get("temp_max", 273.15))
            humidities.append(main.get("humidity", 0))
            wind_speeds.append(wind.get("speed", 0))
            icons.append(weather.get("icon", "01d"))
            descriptions.append(weather.get("description", ""))
            
            if include_hourly:
                hourly_forecasts.append(ForecastAggregator.build_hourly_forecast(entry))
        
        # Select midday icon/description (around noon) or the most common
        midday_index = len(entries) // 2
        
        # Parse date for day name
        try:
            date_obj = datetime.strptime(date_str, "%Y-%m-%d")
            day_name = date_obj.strftime("%A")
        except ValueError:
            day_name = ""
        
        return DailyForecast(
            date=date_str,
            day_name=day_name,
            temp_min=TemperatureConverter.kelvin_to_celsius_floor(min(temps_min)),
            temp_max=TemperatureConverter.kelvin_to_celsius_ceil(max(temps_max)),
            icon=icons[midday_index] if icons else "01d",
            description=descriptions[midday_index] if descriptions else "",
            humidity=round(sum(humidities) / len(humidities)) if humidities else 0,
            wind_speed=round(sum(wind_speeds) / len(wind_speeds), 1) if wind_speeds else 0,
            hourly=hourly_forecasts
        )


class WeatherService:
    """
    Facade for weather operations.
    Coordinates between API client and data aggregation.
    """
    
    def __init__(self, api_client: Optional[WeatherApiClient] = None):
        self._api_client = api_client or WeatherApiClient(api_key)
        self._aggregator = ForecastAggregator()
    
    def get_weekly_forecast(self, city_name: str) -> WeeklyForecastResult:
        """
        Retrieves and processes weekly forecast for a city.
        
        Args:
            city_name: Name of the city.
            
        Returns:
            WeeklyForecastResult containing current weather and daily forecasts.
            
        Raises:
            CityNotFoundException: If city is not found.
            ApiConnectionException: If API connection fails.
        """
        raw_data = self._api_client.get_forecast(city_name)
        
        forecast_list = raw_data.get("list", [])
        city_data = raw_data.get("city", {})
        
        # Extract current weather from first entry
        current_entry = forecast_list[0] if forecast_list else {}
        current = self._build_current_weather(current_entry, city_data)
        
        # Aggregate to daily forecasts
        daily_data = self._aggregator.aggregate_to_daily(forecast_list)
        
        daily_forecasts = []
        for date_str in sorted(daily_data.keys())[:7]:  # Limit to 7 days
            summary = self._aggregator.calculate_daily_summary(date_str, daily_data[date_str])
            daily_forecasts.append(summary)
        
        return WeeklyForecastResult(current=current, daily_forecasts=daily_forecasts)
    
    def _build_current_weather(self, entry: Dict[str, Any], city_data: Dict[str, Any]) -> CurrentWeather:
        """Builds CurrentWeather DTO from raw API data."""
        main = entry.get("main", {})
        weather = entry.get("weather", [{}])[0]
        wind = entry.get("wind", {})
        clouds = entry.get("clouds", {})
        
        return CurrentWeather(
            city_name=city_data.get("name", "Unknown"),
            country=city_data.get("country", ""),
            date=entry.get("dt_txt", ""),
            temp=TemperatureConverter.kelvin_to_celsius(main.get("temp", 273.15)),
            icon=weather.get("icon", "01d"),
            cloud=clouds.get("all", 0),
            wind=wind.get("speed", 0),
            degree=wind.get("deg", 0),
            status=weather.get("description", ""),
            pressure=main.get("pressure", 0),
            humidity=main.get("humidity", 0),
            sea_level=main.get("sea_level", 0)
        )
    
    def get_daily_detail(self, city_name: str, date: str) -> Optional[DailyForecast]:
        """
        Retrieves detailed forecast for a specific date.
        
        Args:
            city_name: Name of the city.
            date: Date string in YYYY-MM-DD format.
            
        Returns:
            DailyForecast with hourly breakdown, or None if date not found.
        """
        raw_data = self._api_client.get_forecast(city_name)
        forecast_list = raw_data.get("list", [])
        daily_data = self._aggregator.aggregate_to_daily(forecast_list)
        
        if date in daily_data:
            return self._aggregator.calculate_daily_summary(date, daily_data[date], include_hourly=True)
        return None
    
    def get_city_info(self, city_name: str) -> Dict[str, str]:
        """
        Retrieves basic city information.
        
        Args:
            city_name: Name of the city.
            
        Returns:
            Dictionary with city name and country.
        """
        raw_data = self._api_client.get_forecast(city_name)
        city_data = raw_data.get("city", {})
        return {
            "city_name": city_data.get("name", "Unknown"),
            "city_country": city_data.get("country", "")
        }
    
    def build_template_context(self, forecast_result: WeeklyForecastResult) -> Dict[str, Any]:
        """
        Transforms WeeklyForecastResult into template context dictionary.
        Adapter pattern - converts internal DTOs to template-compatible format.
        """
        current = forecast_result.current
        
        # Extract today's date (YYYY-MM-DD) from current datetime string
        today_date = current.date.split(" ")[0] if current.date else ""
        
        context = {
            "city_name": current.city_name,
            "city_country": current.country,
            "wind": current.wind,
            "degree": current.degree,
            "status": current.status,
            "cloud": current.cloud,
            "date": current.date,
            "today_date": today_date,
            "temp": current.temp,
            "pressure": current.pressure,
            "humidity": current.humidity,
            "sea_level": current.sea_level,
            "icon": current.icon,
            "weekly_forecast": forecast_result.daily_forecasts,
        }
        
        # Maintain backward compatibility with existing template variables
        for i, daily in enumerate(forecast_result.daily_forecasts[:7]):
            if i == 0:
                continue  # Skip first day (current)
            context[f"date{i}"] = daily.date
            context[f"temp_min{i}"] = daily.temp_min
            context[f"temp_max{i}"] = daily.temp_max
            context[f"icon{i}"] = daily.icon
        
        return context
    
    def build_daily_detail_context(self, city_name: str, city_country: str, daily: DailyForecast) -> Dict[str, Any]:
        """
        Builds template context for daily detail view.
        
        Args:
            city_name: Name of the city.
            city_country: Country code.
            daily: DailyForecast with hourly data.
            
        Returns:
            Template context dictionary.
        """
        return {
            "city_name": city_name,
            "city_country": city_country,
            "date": daily.date,
            "day_name": daily.day_name,
            "temp_min": daily.temp_min,
            "temp_max": daily.temp_max,
            "icon": daily.icon,
            "description": daily.description,
            "humidity": daily.humidity,
            "wind_speed": daily.wind_speed,
            "hourly_forecast": daily.hourly,
        }
