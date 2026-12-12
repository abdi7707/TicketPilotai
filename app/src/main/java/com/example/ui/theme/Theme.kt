package com.example.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable

private val TicketPilotDarkColorScheme = darkColorScheme(
    primary = ElectricCyan,
    onPrimary = NavyAbyss,
    primaryContainer = CyanMuted,
    onPrimaryContainer = CrispIce,
    secondary = EmeraldSuccess,
    onSecondary = NavyAbyss,
    secondaryContainer = EmeraldContainer,
    onSecondaryContainer = EmeraldSuccess,
    tertiary = AmberProcessing,
    onTertiary = NavyAbyss,
    tertiaryContainer = AmberContainer,
    onTertiaryContainer = AmberProcessing,
    background = NavyAbyss,
    onBackground = CrispIce,
    surface = NavySurface,
    onSurface = CrispIce,
    surfaceVariant = NavyCard,
    onSurfaceVariant = SlateMuted,
    surfaceContainerHigh = NavyElevated,
    outline = NavyOutline,
    error = CoralAlert,
    onError = NavyAbyss,
    errorContainer = CoralContainer,
    onErrorContainer = CoralAlert,
)

@Composable
fun TicketPilotTheme(
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = TicketPilotDarkColorScheme,
        typography = TicketPilotTypography,
        content = content,
    )
}
