#!/usr/bin/env python
import os
import requests

station_code = os.environ.get('WMATA_STATION_CODE', 'E02')

WMATA_KEY = os.environ.get('WMATA_KEY')
if not WMATA_KEY:
    print("WARNING: WMATA_KEY not set in environment")


class Trains:
    @staticmethod
    def get_station_coords():
        try:
            print("getting station")
            response = requests.get(
                "https://api.wmata.com/Rail.svc/json/jStationInfo?StationCode=" + station_code,
                headers={'api_key': WMATA_KEY},
            ).json()
            return [response['Lat'], response['Lon']]
        except Exception as e:
            print(e)
            return []

    @staticmethod
    def get_predictions():
        try:
            response = requests.get(
                "https://api.wmata.com/StationPrediction.svc/json/GetPrediction/" + station_code,
                headers={'api_key': WMATA_KEY},
            ).json()
            trains = []
            for i in response['Trains']:
                if i['Line'] not in ["No", "--"]:
                    trains.append({
                        'line': i['Line'],
                        'destination': i['Destination'],
                        'arrival': i['Min'],
                    })
            return trains
        except Exception as e:
            print(e)
            return []
