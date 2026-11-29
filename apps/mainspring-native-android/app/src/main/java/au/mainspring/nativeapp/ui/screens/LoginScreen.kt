package au.mainspring.nativeapp.ui.screens

import au.mainspring.nativeapp.ui.PrimaryAction as Button
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.animation.core.LinearEasing
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.PathMeasure
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.PI
import kotlin.math.ceil
import kotlin.math.exp
import kotlin.math.round
import kotlin.math.sin
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import au.mainspring.nativeapp.AuthUiState
import au.mainspring.nativeapp.BuildConfig
import au.mainspring.nativeapp.LoginPrefs
import androidx.compose.material3.Checkbox
import au.mainspring.nativeapp.api.ApiClient

/**
 * Sign-in in the "pill" style: soft lavender-grey ground, centred mark and two-line bold heading,
 * underline-only fields, and one full-width pill button. Change [LoginStyle.Accent] to re-colour it.
 */
private object LoginStyle {
    val Background = Color(0xFFF5F4F8)
    val Ink = Color(0xFF170B3B)
    val Muted = Color(0xFF5C5B70)
    val Line = Color(0xFFDCDBE4)
    val Accent = au.mainspring.nativeapp.ui.Mainspring.Accent
}

@Composable
fun LoginScreen(
    state: AuthUiState,
    apiBaseUrl: String,
    onLogin: (String, String, String, String) -> Unit,
) {
    var slug by rememberSaveable { mutableStateOf(LoginPrefs.rememberedShopId()) }
    var rememberShop by rememberSaveable { mutableStateOf(LoginPrefs.rememberEnabled()) }
    var email by rememberSaveable { mutableStateOf(if(state.sessionEnded) LoginPrefs.lastEmail() else "") }
    var password by remember { mutableStateOf("") }
    var serverUrl by remember { mutableStateOf(ApiClient.getEffectiveBaseUrl()) }
    var showServerConfig by remember { mutableStateOf(false) }
    var showPassword by remember { mutableStateOf(false) }
    val submit = { LoginPrefs.save(slug, rememberShop); LoginPrefs.saveEmail(email); onLogin(slug, email, password, serverUrl) }

    val ink = LoginStyle.Ink; val muted = LoginStyle.Muted; val accent = LoginStyle.Accent
    // Underline-only fields: no box, a hairline that turns accent on focus, labels that float up when filled.
    val underline = TextFieldDefaults.colors(
        focusedContainerColor = Color.Transparent, unfocusedContainerColor = Color.Transparent, disabledContainerColor = Color.Transparent,
        focusedIndicatorColor = accent, unfocusedIndicatorColor = LoginStyle.Line, disabledIndicatorColor = LoginStyle.Line.copy(alpha = 0.6f),
        focusedTextColor = ink, unfocusedTextColor = ink, disabledTextColor = muted,
        focusedLabelColor = accent, unfocusedLabelColor = muted, disabledLabelColor = muted.copy(alpha = 0.7f),
        focusedSupportingTextColor = muted, unfocusedSupportingTextColor = muted, disabledSupportingTextColor = muted,
        cursorColor = accent)
    val fieldText = MaterialTheme.typography.bodyLarge.copy(fontSize = 16.sp)
    val pill = RoundedCornerShape(50)
    // Pointing the app at another server is for developers: debug builds that are not aimed at the live site (so the phone test APK for mainspring.au hides it too).
    val canConfigureServer = BuildConfig.DEBUG && !BuildConfig.API_BASE_URL.startsWith("https://mainspring.au")

    Box(Modifier.fillMaxSize().background(LoginStyle.Background)) {
    Column(
        Modifier
            .fillMaxSize()
            .statusBarsPadding()
            .navigationBarsPadding()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 24.dp, vertical = 8.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        // Top bar: the developer-only connection toggle sits where a text action would, top right.
        Row(Modifier.fillMaxWidth().heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically) {
            Spacer(Modifier.weight(1f))
            if(canConfigureServer) TextButton(onClick = { showServerConfig = !showServerConfig }) {
                Text(if (showServerConfig) "HIDE SERVER" else "SERVER", color = accent, fontWeight = FontWeight.SemiBold, letterSpacing = 0.4.sp)
            }
        }
        Spacer(Modifier.height(32.dp))
        MainspringMark(
            windNotches = password.length, signingIn = state.loading, failed = state.error != null,
            modifier = Modifier.size(84.dp).semantics { contentDescription = "Mainspring logo" },
        )
        Spacer(Modifier.height(20.dp))
        val headingStyle = MaterialTheme.typography.headlineSmall.copy(fontSize = 26.sp, lineHeight = 36.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.3).sp)
        if(state.sessionEnded) {
            Text("Welcome back to\nMainspring", Modifier.semantics { heading() }.testTag("welcome-back"), style = headingStyle, color = ink, textAlign = TextAlign.Center)
            Text("It has been a while, so please sign in again. Your shop ID is filled in and your drafts are kept.",
                Modifier.padding(top = 10.dp).widthIn(max = 340.dp), style = MaterialTheme.typography.bodyMedium, color = muted, textAlign = TextAlign.Center)
        } else Text("Sign in to\nMainspring", Modifier.semantics { heading() }, style = headingStyle, color = ink, textAlign = TextAlign.Center)
        Spacer(Modifier.height(28.dp))

        Column(Modifier.fillMaxWidth().widthIn(max = 460.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            if(canConfigureServer && showServerConfig) {
                TextField(
                    value = serverUrl, onValueChange = { serverUrl = it }, label = { Text("Server Base URL") }, singleLine = true, textStyle = fieldText,
                    modifier = Modifier.fillMaxWidth(), supportingText = { Text("Example: http://10.0.2.2:8000/ or https://mainspring.au") }, colors = underline,
                )
            }
            TextField(
                value = slug, onValueChange = { slug = it }, label = { Text("Shop ID (optional)") }, textStyle = fieldText,
                supportingText = { Text("Leave blank to sign in using email and password across your shops.") },
                enabled = !state.loading, keyboardOptions = KeyboardOptions(imeAction = ImeAction.Next), singleLine = true,
                modifier = Modifier.fillMaxWidth(), colors = underline,
            )
            TextField(
                value = email, onValueChange = { email = it }, label = { Text("Email") }, enabled = !state.loading, textStyle = fieldText,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email, imeAction = ImeAction.Next), singleLine = true,
                modifier = Modifier.fillMaxWidth(), colors = underline,
            )
            TextField(
                value = password, onValueChange = { password = it }, label = { Text("Password") }, enabled = !state.loading, textStyle = fieldText,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
                keyboardActions = KeyboardActions(onDone = { if(!state.loading && email.isNotBlank() && password.isNotBlank()) submit() }),
                singleLine = true,
                visualTransformation = if(showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                trailingIcon = {
                    IconButton(onClick = { showPassword = !showPassword }, modifier = Modifier.semantics { contentDescription = if(showPassword) "Hide password" else "Show password" }) {
                        EyeIcon(crossed = showPassword, color = muted, modifier = Modifier.size(24.dp))
                    }
                },
                modifier = Modifier.fillMaxWidth(), colors = underline,
            )
            Row(Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(value = rememberShop, enabled = !state.loading, role = Role.Checkbox, onValueChange = { rememberShop = it }), verticalAlignment = Alignment.CenterVertically) {
                Checkbox(checked = rememberShop, onCheckedChange = null, enabled = !state.loading, colors = androidx.compose.material3.CheckboxDefaults.colors(checkedColor = accent, checkmarkColor = Color.White, uncheckedColor = muted))
                Spacer(Modifier.size(10.dp))
                Text("Remember shop ID", style = MaterialTheme.typography.bodyMedium, color = ink)
            }
            state.error?.let {
                au.mainspring.nativeapp.ui.ErrorBanner(it) // announced as an assertive live region
            }
            Spacer(Modifier.height(12.dp))
            Button(
                onClick = { submit() },
                enabled = !state.loading && email.isNotBlank() && password.isNotBlank(),
                modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp),
                shape = pill,
                colors = androidx.compose.material3.ButtonDefaults.buttonColors(containerColor = accent, contentColor = Color.White,
                    disabledContainerColor = accent.copy(alpha = 0.4f), disabledContentColor = Color.White),
                elevation = null,
            ) {
                if (state.loading) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(22.dp).semantics { contentDescription = "Signing in" },
                        strokeWidth = 2.dp, color = Color.White,
                    )
                } else {
                    Text("Sign in", style = MaterialTheme.typography.titleMedium.copy(fontSize = 16.sp, fontWeight = FontWeight.SemiBold))
                }
            }
            Spacer(Modifier.height(16.dp))
        }
    }
    }
}

/** Hour marks of the Mainspring badge, clockwise from 12: x1, y1, x2, y2, stroke width, alpha (badge viewBox units). */
private val BadgeTicks = listOf(
    floatArrayOf(118f, 31f, 118f, 42f, 2.5f, 1f), floatArrayOf(155f, 42f, 150f, 51f, 1f, 0.5f), floatArrayOf(182f, 68f, 174f, 73f, 1f, 0.5f),
    floatArrayOf(181f, 105f, 192f, 105f, 2.5f, 1f), floatArrayOf(182f, 142f, 174f, 137f, 1f, 0.5f), floatArrayOf(155f, 168f, 150f, 159f, 1f, 0.5f),
    floatArrayOf(118f, 168f, 118f, 179f, 2.5f, 1f), floatArrayOf(81f, 168f, 86f, 159f, 1f, 0.5f), floatArrayOf(54f, 142f, 62f, 137f, 1f, 0.5f),
    floatArrayOf(44f, 105f, 55f, 105f, 2.5f, 1f), floatArrayOf(54f, 68f, 62f, 73f, 1f, 0.5f), floatArrayOf(81f, 42f, 86f, 51f, 1f, 0.5f),
)

/** The red half-spring from res/drawable/ic_launcher_vector.xml, drawn from the centre outward. */
private const val BadgeSpringPath = "M 118 90 A 15 15 0 0 1 118 120 L 118 125 A 20 20 0 0 0 118 85 L 118 77 A 28 28 0 0 1 118 133 L 118 141 A 36 36 0 0 0 118 69 L 118 59 A 46 46 0 0 1 118 151"

/**
 * The real Mainspring badge (same geometry as the launcher icon), assembled on first show: the dial fades and
 * grows in, the hour marks appear clockwise from 12, the red spring draws from the centre outward while winding
 * one and a half turns around the pin, overshooting slightly and settling into place, and the centre pin pops in
 * last. About 2.5 seconds in total, most of it the spring.
 *
 * After that it follows sign-in ("wind to start"):
 * - each password character winds the spring back a notch (24 degrees) and draws it slightly tighter, with a
 *   ratchet overshoot, a pin "click" and a light haptic tick;
 * - while [signingIn], the spring lets go and spins (speeding up to 420 degrees a second) while a red mark runs
 *   round the hour marks like a second hand;
 * - when sign-in ends without an error the spring swings into its resting angle and the pin re-seats; when it
 *   ends with an error ([failed]) it jolts to a stop with a short shudder and unwinds back to rest.
 * With system animations switched off, none of this moves: the finished badge shows and the 12 o'clock mark
 * lights while signing in.
 */
@Composable
private fun MainspringMark(windNotches: Int, signingIn: Boolean, failed: Boolean, modifier: Modifier = Modifier) {
    val dial = remember { Animatable(0f) }
    val ticks = remember { Animatable(0f) }
    val coil = remember { Animatable(0f) }
    val coilTurn = remember { Animatable(-540f) }
    val pin = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        // The face comes in quickly (about half a second); the spring takes its time.
        launch { dial.animateTo(1f, tween(durationMillis = 180, easing = FastOutSlowInEasing)) }
        launch { ticks.animateTo(1f, tween(durationMillis = 425, delayMillis = 60, easing = LinearEasing)) }
        launch { coil.animateTo(1f, tween(durationMillis = 1800, delayMillis = 300, easing = FastOutSlowInEasing)) }
        // Damping 0.6 on an extra-soft spring (half of StiffnessVeryLow): a slow wind that swings about
        // 50 degrees past its resting angle, then settles.
        launch { delay(300); coilTurn.animateTo(0f, spring(dampingRatio = 0.6f, stiffness = 25f)) }
        launch { delay(2300); pin.animateTo(1f, spring(dampingRatio = 0.45f, stiffness = Spring.StiffnessMediumLow)) }
    }

    // Sign-in response, layered on top of the intro: [wind] adds to the intro turn, [tight] scales the spring
    // about the pin, [click] scales the pin, and [lit] is the hour mark shown red while signing in (-1 for none).
    val wind = remember { Animatable(0f) }
    val tight = remember { Animatable(1f) }
    val click = remember { Animatable(1f) }
    var lit by remember { mutableIntStateOf(-1) }
    var wasSigningIn by remember { mutableStateOf(false) }
    val haptics = LocalHapticFeedback.current
    val context = LocalContext.current
    // Hand-driven frame loops below don't follow the system animation scale on their own, so check it once.
    val motionOff = remember {
        android.provider.Settings.Global.getFloat(context.contentResolver, android.provider.Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f
    }
    LaunchedEffect(windNotches) {
        if (signingIn) return@LaunchedEffect
        val notches = windNotches.coerceAtMost(14)
        if (notches > 0) haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
        launch { wind.animateTo(-notches * 24f, spring(dampingRatio = 0.45f, stiffness = Spring.StiffnessMedium)) }
        launch { tight.animateTo(1f - notches.coerceAtMost(12) * 0.02f, spring(stiffness = Spring.StiffnessMedium)) }
        if (notches > 0) launch { click.snapTo(1.18f); click.animateTo(1f, spring(dampingRatio = 0.5f, stiffness = Spring.StiffnessMedium)) }
    }
    LaunchedEffect(signingIn) {
        if (signingIn) {
            wasSigningIn = true
            launch { tight.animateTo(1f, tween(durationMillis = 400)) }
            if (motionOff) { lit = 0; return@LaunchedEffect }
            val base = wind.value
            val start = withFrameNanos { it }
            while (true) {
                val t = (withFrameNanos { it } - start) / 1_000_000_000f
                // Speeds up to 420 degrees a second over the first 0.35 s, then spins steadily until sign-in ends.
                val turned = if (t < 0.35f) 420f * t * t / 0.7f else 420f * 0.175f + 420f * (t - 0.35f)
                wind.snapTo(base + turned)
                lit = (t * 10f).toInt() % 12
            }
        } else if (wasSigningIn) {
            wasSigningIn = false
            lit = -1
            val from = wind.value
            if (failed) {
                haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                if (!motionOff) {
                    // Jolt to a stop: a short, fast-decaying shudder about where it stopped.
                    val start = withFrameNanos { it }
                    while (true) {
                        val t = (withFrameNanos { it } - start) / 1_000_000_000f
                        if (t > 0.35f) break
                        wind.snapTo(from + 7f * exp(-t / 0.08f) * sin(2f * PI.toFloat() * 16f * t))
                    }
                }
                wind.animateTo(round(from / 360f) * 360f, tween(durationMillis = 600, easing = FastOutSlowInEasing))
            } else {
                launch { click.snapTo(0f); click.animateTo(1f, spring(dampingRatio = 0.45f, stiffness = Spring.StiffnessMediumLow)) }
                wind.animateTo(ceil(from / 360f) * 360f + 360f, spring(dampingRatio = 0.55f, stiffness = Spring.StiffnessLow))
            }
            // Whole turns look identical, so drop them; the next keystroke winds from rest.
            wind.snapTo(0f)
        }
    }
    val springPath = remember { PathParser().parsePathString(BadgeSpringPath).toPath() }
    val measure = remember(springPath) { PathMeasure().apply { setPath(springPath, false) } }
    val ink = Color(0xFF0A0A0A); val vermilion = Color(0xFFE8452A); val face = Color(0xFFF7F7F4)
    val hub = Offset(118f, 105f)
    Canvas(modifier) {
        // The badge artwork lives in a 160-unit box offset by (38, 25); scale it to this canvas.
        withTransform({ scale(size.minDimension / 160f, pivot = Offset.Zero); translate(-38f, -25f) }) {
            val d = dial.value
            if (d > 0f) scale(0.86f + 0.14f * d, pivot = hub) {
                drawCircle(face, 74f, hub, alpha = d)
                drawCircle(ink, 74f, hub, alpha = d, style = Stroke(2.5f))
                drawCircle(ink, 63f, hub, alpha = 0.35f * d, style = Stroke(0.5f, pathEffect = PathEffect.dashPathEffect(floatArrayOf(2f, 4.6f))))
            }
            // 425 ms across the twelve marks: each starts 25 ms after the last and fades in over 150 ms.
            val elapsed = ticks.value * 425f
            val litMark = lit
            BadgeTicks.forEachIndexed { i, t ->
                val a = ((elapsed - i * 25f) / 150f).coerceIn(0f, 1f)
                val isLit = litMark >= 0 && i == litMark
                val isTrail = litMark >= 0 && i == (litMark + 11) % 12
                when {
                    isLit -> drawLine(vermilion, Offset(t[0], t[1]), Offset(t[2], t[3]), strokeWidth = 3.2f, cap = StrokeCap.Round, alpha = a)
                    isTrail -> drawLine(vermilion, Offset(t[0], t[1]), Offset(t[2], t[3]), strokeWidth = t[4], cap = StrokeCap.Round, alpha = 0.55f * a)
                    a > 0f -> drawLine(ink, Offset(t[0], t[1]), Offset(t[2], t[3]), strokeWidth = t[4], cap = StrokeCap.Round, alpha = t[5] * a)
                }
            }
            if (coil.value > 0f) {
                val drawn = Path()
                measure.getSegment(0f, measure.length * coil.value, drawn, true)
                rotate(coilTurn.value + wind.value, pivot = hub) {
                    scale(tight.value, pivot = hub) {
                        drawPath(drawn, vermilion, style = Stroke(width = 3f, cap = StrokeCap.Round, join = StrokeJoin.Round))
                    }
                }
            }
            val p = pin.value * click.value
            if (p > 0f) scale(p, pivot = hub) {
                drawCircle(ink, 7f, hub)
                drawCircle(vermilion, 3.5f, hub)
            }
        }
    }
}

/** Outline eye, with a slash when the password is visible (tap to hide). */
@Composable
private fun EyeIcon(crossed: Boolean, color: Color, modifier: Modifier = Modifier) {
    Canvas(modifier) {
        val w = size.width; val h = size.height; val sw = w * 0.075f
        val eye = Path().apply {
            moveTo(w * 0.06f, h * 0.5f)
            cubicTo(w * 0.28f, h * 0.18f, w * 0.72f, h * 0.18f, w * 0.94f, h * 0.5f)
            cubicTo(w * 0.72f, h * 0.82f, w * 0.28f, h * 0.82f, w * 0.06f, h * 0.5f)
            close()
        }
        drawPath(eye, color, style = Stroke(width = sw))
        drawCircle(color, w * 0.13f, center, style = Stroke(width = sw))
        if (crossed) drawLine(color, Offset(w * 0.14f, h * 0.14f), Offset(w * 0.86f, h * 0.86f), strokeWidth = sw, cap = StrokeCap.Round)
    }
}
