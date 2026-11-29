package au.mainspring.nativeapp.ui.screens

import au.mainspring.nativeapp.ui.PrimaryAction as Button
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.graphics.drawscope.rotate
import kotlinx.coroutines.launch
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
        MainspringMark(ink, Modifier.size(52.dp).semantics { contentDescription = "Mainspring logo" })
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

/**
 * Solid disc with a white mainspring coil: the sign-in mark. On first show the coil draws itself out from
 * the centre while turning, then settles with a small spring overshoot. Compose skips both animations when
 * the phone's animations are switched off, so the finished mark shows straight away.
 */
@Composable
private fun MainspringMark(color: Color, modifier: Modifier = Modifier) {
    val drawn = remember { Animatable(0f) }
    val turn = remember { Animatable(-300f) }
    LaunchedEffect(Unit) {
        launch { drawn.animateTo(1f, tween(durationMillis = 1100, easing = FastOutSlowInEasing)) }
        launch { turn.animateTo(0f, spring(dampingRatio = 0.5f, stiffness = Spring.StiffnessVeryLow)) }
    }
    Canvas(modifier) {
        val r = size.minDimension / 2f
        drawCircle(color, r, center)
        val coil = Path()
        val turns = 2.4f
        val steps = (90 * drawn.value).toInt()
        if (steps < 1) return@Canvas
        rotate(turn.value) {
        for (i in 0..steps) {
            // Positions use the full 90-step coil, so a part-drawn coil is the inner part of the finished one.
            val t = i / 90f
            val angle = t * turns * 2f * Math.PI.toFloat()
            val radius = r * (0.12f + 0.58f * t)
            val x = center.x + radius * kotlin.math.cos(angle)
            val y = center.y + radius * kotlin.math.sin(angle)
            if (i == 0) coil.moveTo(x, y) else coil.lineTo(x, y)
        }
        drawPath(coil, Color.White, style = Stroke(width = r * 0.11f, cap = StrokeCap.Round))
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
