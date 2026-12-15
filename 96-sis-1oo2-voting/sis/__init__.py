"""Synthetic two-channel 1oo2 safety-logic simulator; not safety certified."""

from .logic import VotingConfig, VotingLogic, SensorReading, adc_self_test

__all__=["VotingConfig","VotingLogic","SensorReading","adc_self_test"]
