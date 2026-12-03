# SPDX-License-Identifier: AGPL-3.0-only
from rest_framework import serializers

from .models import CycleAutomationSettings, CycleDailySnapshot, CycleTransferLog


class CycleAutomationSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = CycleAutomationSettings
        fields = (
            "auto_transfer",
            "auto_transfer_since",
            "auto_schedule",
            "cycle_duration_days",
            "gap_days",
            "upcoming_count",
            "name_template",
            "updated_at",
        )
        read_only_fields = ("auto_transfer_since", "updated_at")

    def validate_name_template(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Le modèle de nom ne peut pas être vide.")
        return value


class CycleDailySnapshotSerializer(serializers.ModelSerializer):
    total = serializers.IntegerField(read_only=True)

    class Meta:
        model = CycleDailySnapshot
        fields = ("date", "backlog", "unstarted", "started", "completed", "cancelled", "total")


class CycleTransferLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = CycleTransferLog
        fields = ("cycle", "target_cycle", "mode", "transferred_count", "created_at")
