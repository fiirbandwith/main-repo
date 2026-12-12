import React from "react";
import { StyleSheet, Text, TouchableOpacity, View } from "react-native";
import { COLORS } from "../theme/tokens";

export interface MobileZone {
  id: string;
  name: string;
  x: number;
  y: number;
  density: number;
  exitNote: string;
}

interface Props {
  zones: MobileZone[];
  onBoostDensity: (zoneId: string, nextDensity: number) => void;
}

export function FestivalMapCard({ zones, onBoostDensity }: Props) {
  return (
    <View style={styles.card}>
      <View style={styles.header}>
        <Text style={styles.headerText}>HARTĂ PERIMETRU &amp; DENSITATE TEREN</Text>
        <Text style={styles.badge}>COSTINEȘTI</Text>
      </View>

      {/* Reprezentare perimetru Costinești cu pozițiile relative ale zonelor */}
      <View style={styles.perimeterBox}>
        <View style={styles.seaStrip}>
          <Text style={styles.seaLabel}>MAREA NEAGRĂ</Text>
        </View>
        {zones.map((z) => {
          const isHot = z.density >= 75;
          return (
            <View
              key={z.id}
              style={[
                styles.pin,
                {
                  left: `${Math.min(72, Math.max(4, z.x * 85))}%`,
                  top: `${Math.min(82, Math.max(6, z.y * 85))}%`,
                  backgroundColor: isHot ? COLORS.accent : COLORS.surface,
                },
              ]}
            >
              <Text style={[styles.pinText, { color: isHot ? COLORS.bg : COLORS.fg }]}>
                {z.name.split(" ")[0]} {z.density}%
              </Text>
            </View>
          );
        })}
      </View>

      {zones.map((z) => (
        <View key={z.id} style={styles.zoneRow}>
          <View style={{ flex: 1 }}>
            <Text style={styles.zoneName}>
              {z.name} — {z.density}%
            </Text>
            <Text style={styles.zoneNote}>{z.exitNote}</Text>
          </View>
          <View style={styles.stepBtns}>
            <TouchableOpacity
              style={styles.stepBtn}
              onPress={() => onBoostDensity(z.id, Math.max(5, z.density - 10))}
            >
              <Text style={styles.stepBtnText}>-10%</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={[styles.stepBtn, styles.stepBtnAccent]}
              onPress={() => onBoostDensity(z.id, Math.min(100, z.density + 10))}
            >
              <Text style={[styles.stepBtnText, { color: COLORS.bg }]}>+10%</Text>
            </TouchableOpacity>
          </View>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    borderWidth: 2,
    borderColor: COLORS.line,
    backgroundColor: COLORS.surface,
    padding: 12,
    marginBottom: 14,
  },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    borderBottomWidth: 2,
    borderBottomColor: COLORS.lineSoft,
    paddingBottom: 8,
    marginBottom: 10,
  },
  headerText: {
    color: COLORS.fg,
    fontWeight: "700",
    fontSize: 13,
  },
  badge: {
    backgroundColor: COLORS.accent,
    color: COLORS.bg,
    fontWeight: "700",
    fontSize: 11,
    paddingHorizontal: 6,
    paddingVertical: 2,
  },
  perimeterBox: {
    height: 190,
    borderWidth: 2,
    borderColor: COLORS.line,
    backgroundColor: COLORS.bg,
    marginBottom: 12,
    position: "relative",
  },
  seaStrip: {
    position: "absolute",
    right: 0,
    top: 0,
    bottom: 0,
    width: "16%",
    borderLeftWidth: 2,
    borderLeftColor: COLORS.line,
    backgroundColor: COLORS.surface2,
    justifyContent: "center",
    alignItems: "center",
  },
  seaLabel: {
    color: COLORS.fg,
    fontSize: 9,
    fontWeight: "700",
    transform: [{ rotate: "-90deg" }],
    width: 90,
    textAlign: "center",
  },
  pin: {
    position: "absolute",
    borderWidth: 1.5,
    borderColor: COLORS.fg,
    paddingHorizontal: 6,
    paddingVertical: 3,
  },
  pinText: {
    fontSize: 11,
    fontWeight: "700",
  },
  zoneRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    borderWidth: 1.5,
    borderColor: COLORS.lineSoft,
    backgroundColor: COLORS.surface2,
    padding: 8,
    marginBottom: 8,
    gap: 8,
  },
  zoneName: {
    color: COLORS.fg,
    fontWeight: "700",
    fontSize: 13,
  },
  zoneNote: {
    color: COLORS.fgMuted,
    fontSize: 11,
  },
  stepBtns: {
    flexDirection: "row",
    gap: 6,
  },
  stepBtn: {
    borderWidth: 1.5,
    borderColor: COLORS.line,
    backgroundColor: COLORS.surface,
    paddingHorizontal: 8,
    paddingVertical: 6,
  },
  stepBtnAccent: {
    backgroundColor: COLORS.accent,
    borderColor: COLORS.accent,
  },
  stepBtnText: {
    color: COLORS.fg,
    fontWeight: "700",
    fontSize: 11,
  },
});
