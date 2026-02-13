from django.test import TestCase, Client
from django.urls import reverse
from unittest.mock import patch, MagicMock

from weather_api.services import (
    WeatherService,
    WeatherApiClient,
    ForecastAggregator,
    TemperatureConverter,
    CityNotFoundException,
    ApiConnectionException,
    DailyForecast,
    HourlyForecast,
    CurrentWeather,
    WeeklyForecastResult,
)


class TemperatureConverterTest(TestCase):
    """Tests for TemperatureConverter strategy."""
    
    def test_kelvin_to_celsius_freezing_point(self):
        # Arrange
        kelvin = 273.15
        
        # Act
        result = TemperatureConverter.kelvin_to_celsius(kelvin)
        
        # Assert
        self.assertEqual(result, 0)
    
    def test_kelvin_to_celsius_floor(self):
        # Arrange
        kelvin = 295.7  # 22.55°C
        
        # Act
        result = TemperatureConverter.kelvin_to_celsius_floor(kelvin)
        
        # Assert
        self.assertEqual(result, 22)
    
    def test_kelvin_to_celsius_ceil(self):
        # Arrange
        kelvin = 295.2  # 22.05°C
        
        # Act
        result = TemperatureConverter.kelvin_to_celsius_ceil(kelvin)
        
        # Assert
        self.assertEqual(result, 23)


class ForecastAggregatorTest(TestCase):
    """Tests for ForecastAggregator."""
    
    def test_aggregate_to_daily_groups_by_date(self):
        # Arrange
        forecast_list = [
            {"dt_txt": "2024-01-15 09:00:00", "main": {"temp": 280}},
            {"dt_txt": "2024-01-15 12:00:00", "main": {"temp": 285}},
            {"dt_txt": "2024-01-16 09:00:00", "main": {"temp": 282}},
        ]
        
        # Act
        result = ForecastAggregator.aggregate_to_daily(forecast_list)
        
        # Assert
        self.assertEqual(len(result), 2)
        self.assertIn("2024-01-15", result)
        self.assertIn("2024-01-16", result)
        self.assertEqual(len(result["2024-01-15"]), 2)
        self.assertEqual(len(result["2024-01-16"]), 1)
    
    def test_calculate_daily_summary_computes_min_max(self):
        # Arrange
        entries = [
            {
                "dt_txt": "2024-01-15 09:00:00",
                "main": {"temp": 277.0, "temp_min": 275.0, "temp_max": 280.0, "humidity": 60, "pressure": 1013},
                "weather": [{"icon": "01d", "description": "clear"}],
                "wind": {"speed": 5.0, "deg": 180},
                "clouds": {"all": 10}
            },
            {
                "dt_txt": "2024-01-15 12:00:00",
                "main": {"temp": 282.0, "temp_min": 278.0, "temp_max": 285.0, "humidity": 70, "pressure": 1015},
                "weather": [{"icon": "02d", "description": "clouds"}],
                "wind": {"speed": 7.0, "deg": 200},
                "clouds": {"all": 30}
            },
        ]
        
        # Act
        result = ForecastAggregator.calculate_daily_summary("2024-01-15", entries)
        
        # Assert
        self.assertEqual(result.temp_min, 1)  # floor(275-273.15)
        self.assertEqual(result.temp_max, 12)  # ceil(285-273.15)
        self.assertEqual(result.humidity, 65)
        self.assertEqual(result.wind_speed, 6.0)
        self.assertEqual(result.day_name, "Monday")
    
    def test_calculate_daily_summary_includes_hourly(self):
        # Arrange
        entries = [
            {
                "dt_txt": "2024-01-15 09:00:00",
                "main": {"temp": 280.0, "temp_min": 278.0, "temp_max": 282.0, "humidity": 60, "pressure": 1013},
                "weather": [{"icon": "01d", "description": "clear sky"}],
                "wind": {"speed": 5.0, "deg": 180},
                "clouds": {"all": 10}
            },
        ]
        
        # Act
        result = ForecastAggregator.calculate_daily_summary("2024-01-15", entries, include_hourly=True)
        
        # Assert
        self.assertEqual(len(result.hourly), 1)
        self.assertEqual(result.hourly[0].time, "09:00")
        self.assertEqual(result.hourly[0].temp, 7)  # round(280-273.15)
    
    def test_build_hourly_forecast(self):
        # Arrange
        entry = {
            "dt_txt": "2024-01-15 12:00:00",
            "main": {"temp": 285.0, "temp_min": 283.0, "temp_max": 287.0, "humidity": 65, "pressure": 1010},
            "weather": [{"icon": "02d", "description": "few clouds"}],
            "wind": {"speed": 8.5, "deg": 220},
            "clouds": {"all": 25}
        }
        
        # Act
        result = ForecastAggregator.build_hourly_forecast(entry)
        
        # Assert
        self.assertEqual(result.time, "12:00")
        self.assertEqual(result.temp, 12)
        self.assertEqual(result.humidity, 65)
        self.assertEqual(result.wind_speed, 8.5)
        self.assertEqual(result.clouds, 25)


class WeatherApiClientTest(TestCase):
    """Tests for WeatherApiClient repository."""
    
    @patch('weather_api.services.requests.get')
    def test_get_forecast_returns_data(self, mock_get):
        # Arrange
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "city": {"name": "London"},
            "list": [{"main": {"temp": 280}}]
        }
        mock_get.return_value = mock_response
        client = WeatherApiClient("test_key")
        
        # Act
        result = client.get_forecast("london")
        
        # Assert
        self.assertEqual(result["city"]["name"], "London")
    
    @patch('weather_api.services.requests.get')
    def test_get_forecast_raises_city_not_found(self, mock_get):
        # Arrange
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.json.return_value = {"cod": "404", "message": "city not found"}
        mock_get.return_value = mock_response
        client = WeatherApiClient("test_key")
        
        # Act & Assert
        with self.assertRaises(CityNotFoundException):
            client.get_forecast("nonexistent")


class WeatherServiceTest(TestCase):
    """Tests for WeatherService facade."""
    
    @patch.object(WeatherApiClient, 'get_forecast')
    def test_get_weekly_forecast_returns_result(self, mock_get_forecast):
        # Arrange
        mock_get_forecast.return_value = {
            "city": {"name": "London", "country": "GB"},
            "list": [
                {
                    "dt_txt": "2024-01-15 12:00:00",
                    "main": {"temp": 280, "temp_min": 278, "temp_max": 282, 
                             "pressure": 1013, "humidity": 65, "sea_level": 1013},
                    "weather": [{"icon": "01d", "description": "clear sky", "main": "Clear"}],
                    "wind": {"speed": 5.0, "deg": 180},
                    "clouds": {"all": 10}
                }
            ]
        }
        service = WeatherService()
        
        # Act
        result = service.get_weekly_forecast("london")
        
        # Assert
        self.assertIsInstance(result, WeeklyForecastResult)
        self.assertEqual(result.current.city_name, "London")
        self.assertEqual(result.current.country, "GB")
    
    @patch.object(WeatherApiClient, 'get_forecast')
    def test_build_template_context_includes_weekly_forecast(self, mock_get_forecast):
        # Arrange
        mock_get_forecast.return_value = {
            "city": {"name": "Paris", "country": "FR"},
            "list": [
                {
                    "dt_txt": f"2024-01-{15+i} 12:00:00",
                    "main": {"temp": 280+i, "temp_min": 278, "temp_max": 282,
                             "pressure": 1013, "humidity": 65, "sea_level": 1013},
                    "weather": [{"icon": "01d", "description": "clear", "main": "Clear"}],
                    "wind": {"speed": 5.0, "deg": 180},
                    "clouds": {"all": 10}
                }
                for i in range(5)
            ]
        }
        service = WeatherService()
        
        # Act
        forecast_result = service.get_weekly_forecast("paris")
        context = service.build_template_context(forecast_result)
        
        # Assert
        self.assertIn("weekly_forecast", context)
        self.assertIn("city_name", context)
        self.assertIn("today_date", context)
        self.assertEqual(context["city_name"], "Paris")
        self.assertEqual(context["today_date"], "2024-01-15")


class WeeklyForecastViewTest(TestCase):
    """Integration tests for weekly forecast view."""
    
    def setUp(self):
        self.client = Client()
    
    def test_weekly_forecast_redirects_on_get(self):
        # Act
        response = self.client.get(reverse('weekly_forecast'))
        
        # Assert
        self.assertEqual(response.status_code, 302)
    
    @patch.object(WeatherService, 'get_weekly_forecast')
    @patch.object(WeatherService, 'build_template_context')
    def test_weekly_forecast_renders_on_post(self, mock_context, mock_forecast):
        # Arrange
        mock_context.return_value = {
            "city_name": "London",
            "today_date": "2024-01-15",
            "weekly_forecast": []
        }
        
        # Act
        response = self.client.post(reverse('weekly_forecast'), {"city": "london"})
        
        # Assert
        self.assertEqual(response.status_code, 200)
    
    @patch.object(WeatherService, 'get_weekly_forecast')
    def test_weekly_forecast_handles_city_not_found(self, mock_forecast):
        # Arrange
        mock_forecast.side_effect = CityNotFoundException("City not found")
        
        # Act
        response = self.client.post(reverse('weekly_forecast'), {"city": "nonexistent"})
        
        # Assert
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Not Found")


class DailyDetailViewTest(TestCase):
    """Integration tests for daily detail view."""
    
    def setUp(self):
        self.client = Client()
    
    @patch.object(WeatherService, 'get_city_info')
    @patch.object(WeatherService, 'get_daily_detail')
    @patch.object(WeatherService, 'build_daily_detail_context')
    def test_daily_detail_renders(self, mock_context, mock_daily, mock_city):
        # Arrange
        mock_city.return_value = {"city_name": "London", "city_country": "GB"}
        mock_daily.return_value = DailyForecast(
            date="2024-01-15",
            day_name="Monday",
            temp_min=5,
            temp_max=12,
            icon="01d",
            description="clear",
            humidity=65,
            wind_speed=5.0,
            hourly=[]
        )
        mock_context.return_value = {
            "city_name": "London",
            "city_country": "GB",
            "date": "2024-01-15",
            "day_name": "Monday",
            "hourly_forecast": []
        }
        
        # Act
        response = self.client.get(reverse('daily_detail', args=['london', '2024-01-15']))
        
        # Assert
        self.assertEqual(response.status_code, 200)
    
    @patch.object(WeatherService, 'get_city_info')
    def test_daily_detail_handles_city_not_found(self, mock_city):
        # Arrange
        mock_city.side_effect = CityNotFoundException("City not found")
        
        # Act
        response = self.client.get(reverse('daily_detail', args=['nonexistent', '2024-01-15']))
        
        # Assert
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Not Found")
    
    @patch.object(WeatherService, 'get_city_info')
    @patch.object(WeatherService, 'get_daily_detail')
    def test_daily_detail_handles_date_not_found(self, mock_daily, mock_city):
        # Arrange
        mock_city.return_value = {"city_name": "London", "city_country": "GB"}
        mock_daily.return_value = None
        
        # Act
        response = self.client.get(reverse('daily_detail', args=['london', '2024-12-31']))
        
        # Assert
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No forecast available")
