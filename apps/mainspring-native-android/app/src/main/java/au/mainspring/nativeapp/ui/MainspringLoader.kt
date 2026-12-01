package au.mainspring.nativeapp.ui

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.progressSemantics
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.runtime.getValue
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/** Hour marks of the Mainspring badge, clockwise from 12: x1, y1, x2, y2, stroke width, alpha (badge viewBox units). */
internal val BadgeTicks = listOf(
    floatArrayOf(118f, 31f, 118f, 42f, 2.5f, 1f), floatArrayOf(155f, 42f, 150f, 51f, 1f, 0.5f), floatArrayOf(182f, 68f, 174f, 73f, 1f, 0.5f),
    floatArrayOf(181f, 105f, 192f, 105f, 2.5f, 1f), floatArrayOf(182f, 142f, 174f, 137f, 1f, 0.5f), floatArrayOf(155f, 168f, 150f, 159f, 1f, 0.5f),
    floatArrayOf(118f, 168f, 118f, 179f, 2.5f, 1f), floatArrayOf(81f, 168f, 86f, 159f, 1f, 0.5f), floatArrayOf(54f, 142f, 62f, 137f, 1f, 0.5f),
    floatArrayOf(44f, 105f, 55f, 105f, 2.5f, 1f), floatArrayOf(54f, 68f, 62f, 73f, 1f, 0.5f), floatArrayOf(81f, 42f, 86f, 51f, 1f, 0.5f),
)

/** The red half-spring from res/drawable/ic_launcher_vector.xml, starting at the centre and running outward. */
internal const val BadgeSpringPath = "M 118 90 A 15 15 0 0 1 118 120 L 118 125 A 20 20 0 0 0 118 85 L 118 77 A 28 28 0 0 1 118 133 L 118 141 A 36 36 0 0 0 118 69 L 118 59 A 46 46 0 0 1 118 151"

internal val BadgeInk = Color(0xFF0A0A0A)
internal val BadgeVermilion = Color(0xFFE8452A)
internal val BadgeFace = Color(0xFFF7F7F4)
internal val BadgeHub = Offset(118f, 105f)

/** Sizes below this draw the compact loader (spring and pin only): the full dial turns to mush when tiny. */
private val FullBadgeMinSize = 36.dp

/** True when the phone's animations are switched off (Settings > Accessibility > Remove animations). */
@Composable
internal fun systemAnimationsOff(): Boolean {
    val context = LocalContext.current
    return remember {
        android.provider.Settings.Global.getFloat(context.contentResolver, android.provider.Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f
    }
}

/**
 * Mainspring's loading indicator, in place of the stock spinning circle. At [size] 36 dp and up it is the full
 * badge: the red spring spins about the pin while a red mark runs round the hour marks like a second hand (the
 * same motion as signing in). Smaller, it is just the spring spinning about the pin, for buttons and rows.
 * It reports itself as an indeterminate progress bar to accessibility services and tests, like the stock one.
 * With the phone's animations off it holds still, with the 12 o'clock mark lit.
 */
@Composable
fun MainspringLoader(modifier: Modifier = Modifier, size: Dp = 40.dp) {
    val still = systemAnimationsOff()
    val transition = rememberInfiniteTransition(label = "mainspring-loader")
    // 420 degrees a second, the same speed as the sign-in spin.
    val turn by transition.animateFloat(0f, 360f, infiniteRepeatable(tween(durationMillis = 857, easing = LinearEasing), RepeatMode.Restart), label = "spring-turn")
    val mark by transition.animateFloat(0f, 12f, infiniteRepeatable(tween(durationMillis = 1200, easing = LinearEasing), RepeatMode.Restart), label = "running-mark")
    val springPath = remember { PathParser().parsePathString(BadgeSpringPath).toPath() }
    val full = size >= FullBadgeMinSize
    Canvas(modifier.progressSemantics().size(size)) {
        val angle = if (still) 0f else turn
        val lit = if (still) 0 else mark.toInt().coerceIn(0, 11)
        withTransform({ scale(this@Canvas.size.minDimension / 160f, pivot = Offset.Zero); translate(-38f, -25f) }) {
            if (full) {
                drawBadgeFace()
                drawBadgeTicks(lit)
                rotate(angle, pivot = BadgeHub) { drawPath(springPath, BadgeVermilion, style = Stroke(width = 3f, cap = StrokeCap.Round, join = StrokeJoin.Round)) }
                drawBadgePin()
            } else {
                // Compact: the spring alone, scaled up to fill the space the dial would take, with a heavier stroke.
                scale(1.45f, pivot = BadgeHub) {
                    rotate(angle, pivot = BadgeHub) { drawPath(springPath, BadgeVermilion, style = Stroke(width = 6f, cap = StrokeCap.Round, join = StrokeJoin.Round)) }
                    drawBadgePin()
                }
            }
        }
    }
}

/** The white dial with its outline and dashed minute ring, in badge units. */
internal fun DrawScope.drawBadgeFace(alpha: Float = 1f) {
    drawCircle(BadgeFace, 74f, BadgeHub, alpha = alpha)
    drawCircle(BadgeInk, 74f, BadgeHub, alpha = alpha, style = Stroke(2.5f))
    drawCircle(BadgeInk, 63f, BadgeHub, alpha = 0.35f * alpha, style = Stroke(0.5f, pathEffect = PathEffect.dashPathEffect(floatArrayOf(2f, 4.6f))))
}

/** The twelve hour marks; [lit] (0 to 11, or -1 for none) is drawn red with a fainter red mark trailing it. */
internal fun DrawScope.drawBadgeTicks(lit: Int = -1, alphaFor: (Int) -> Float = { 1f }) {
    BadgeTicks.forEachIndexed { i, t ->
        val a = alphaFor(i)
        if (a <= 0f) return@forEachIndexed
        val start = Offset(t[0], t[1]); val end = Offset(t[2], t[3])
        when {
            lit >= 0 && i == lit -> drawLine(BadgeVermilion, start, end, strokeWidth = 3.2f, cap = StrokeCap.Round, alpha = a)
            lit >= 0 && i == (lit + 11) % 12 -> drawLine(BadgeVermilion, start, end, strokeWidth = t[4], cap = StrokeCap.Round, alpha = 0.55f * a)
            else -> drawLine(BadgeInk, start, end, strokeWidth = t[4], cap = StrokeCap.Round, alpha = t[5] * a)
        }
    }
}

/** The black-and-red centre pin. */
internal fun DrawScope.drawBadgePin() {
    drawCircle(BadgeInk, 7f, BadgeHub)
    drawCircle(BadgeVermilion, 3.5f, BadgeHub)
}
