package com.example.ai

import android.util.Log
import com.example.data.OrderLookupResult
import com.example.data.OrderRepository
import com.google.firebase.Firebase
import com.google.firebase.ai.GenerativeModel
import com.google.firebase.ai.ai
import com.google.firebase.ai.type.FunctionCallPart
import com.google.firebase.ai.type.FunctionDeclaration
import com.google.firebase.ai.type.FunctionResponsePart
import com.google.firebase.ai.type.QuotaExceededException
import com.google.firebase.ai.type.RequestTimeoutException
import com.google.firebase.ai.type.Schema
import com.google.firebase.ai.type.ServerException
import com.google.firebase.ai.type.ThinkingLevel
import com.google.firebase.ai.type.Tool
import com.google.firebase.ai.type.content
import com.google.firebase.ai.type.generationConfig
import com.google.firebase.ai.type.thinkingConfig
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive

private const val TAG = "TicketPilotAgent"
private const val PRIMARY_TIMEOUT_MS = 25_000L
private const val FALLBACK_TIMEOUT_MS = 35_000L

private val TRANSIENT_HTTP_STATUS_REGEX = Regex("\\b(?:429|503|504)\\b")
private val NON_TRANSIENT_HTTP_STATUS_REGEX = Regex("\\b(?:400|401|403)\\b")
private val TRANSIENT_SERVER_ERROR_PHRASES = listOf(
    "unavailable",
    "overloaded",
    "high demand",
    "resource exhausted",
    "resource_exhausted",
    "quota",
    "rate limit",
    "too many requests",
    "deadline exceeded",
)

data class ToolExecutionTrace(
    val modelUsed: String,
    val userQuery: String,
    val toolRequested: String? = null,
    val argumentsJson: String? = null,
    val lookupResult: OrderLookupResult? = null,
    val finalResponse: String = "",
    val usedFallbackModel: Boolean = false,
)

class TicketPilotAgent {
    private val lookupOrderDeclaration = FunctionDeclaration(
        name = "lookup_order_status",
        description = "Look up the current shipping status of an order by its ID. Use this tool whenever the user asks about a specific order.",
        parameters = mapOf(
            "order_id" to Schema.string(
                description = "The unique alphanumeric order identifier, such as A123."
            )
        ),
    )

    private val lookupCustomerDeclaration = FunctionDeclaration(
        name = "lookup_customer",
        description = "Look up a customer profile and their order IDs by email address.",
        parameters = mapOf(
            "email" to Schema.string(
                description = "The customer's email address, such as maya.lin@example.com."
            )
        ),
    )

    private val orderTools = listOf(
        Tool.functionDeclarations(listOf(lookupOrderDeclaration, lookupCustomerDeclaration))
    )

    private val systemPrompt = content {
        text(
            "You are TicketPilot AI, a helpful customer order support assistant. " +
                "Whenever the user asks about a specific order, call `lookup_order_status` " +
                "with the order ID. When the user gives a customer email, call `lookup_customer` " +
                "first to get their order IDs, then call `lookup_order_status`. " +
                "Never invent, guess, or assume order details, tracking statuses, or " +
                "delivery dates. Base your final response strictly on the tool results."
        )
    }

    private fun createModel(modelName: String, level: ThinkingLevel): GenerativeModel =
        Firebase.ai.generativeModel(
            modelName = modelName,
            tools = orderTools,
            systemInstruction = systemPrompt,
            generationConfig = generationConfig {
                thinkingConfig = thinkingConfig {
                    thinkingLevel = level
                }
            },
        )

    private val primaryModel by lazy {
        createModel(modelName = "gemini-4-hydrogen", level = ThinkingLevel.LOW)
    }

    private val fallbackModel by lazy {
        createModel(modelName = "gemini-3.5-flash-lite", level = ThinkingLevel.MINIMAL)
    }

    private fun isTransientAiFailure(e: Exception): Boolean {
        if (e is RequestTimeoutException || e is QuotaExceededException) {
            return true
        }
        if (e is ServerException) {
            val message = e.message.orEmpty().lowercase()
            if ("app check" in message || NON_TRANSIENT_HTTP_STATUS_REGEX.containsMatchIn(message)) {
                return false
            }
            return TRANSIENT_HTTP_STATUS_REGEX.containsMatchIn(message) ||
                TRANSIENT_SERVER_ERROR_PHRASES.any { phrase -> phrase in message }
        }
        return false
    }

    suspend fun askOrderQuestion(
        query: String,
        onProgress: (ToolExecutionTrace) -> Unit,
    ): ToolExecutionTrace {
        val trimmedQuery = query.trim()
        require(trimmedQuery.isNotEmpty()) { "Please enter an order question." }

        return try {
            withTimeout(PRIMARY_TIMEOUT_MS) {
                executeToolCallingCycle(
                    model = primaryModel,
                    modelName = "gemini-4-hydrogen",
                    usedFallback = false,
                    userQuery = trimmedQuery,
                    onProgress = onProgress,
                )
            }
        } catch (e: TimeoutCancellationException) {
            currentCoroutineContext().ensureActive()
            Log.w(TAG, "Primary model timed out after ${PRIMARY_TIMEOUT_MS}ms; falling back", e)
            runFallbackCycle(trimmedQuery, onProgress)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            if (!isTransientAiFailure(e)) {
                throw e
            }
            Log.w(TAG, "Primary model hit transient failure; falling back", e)
            runFallbackCycle(trimmedQuery, onProgress)
        }
    }

    private suspend fun runFallbackCycle(
        userQuery: String,
        onProgress: (ToolExecutionTrace) -> Unit,
    ): ToolExecutionTrace = withTimeout(FALLBACK_TIMEOUT_MS) {
        executeToolCallingCycle(
            model = fallbackModel,
            modelName = "gemini-3.5-flash-lite",
            usedFallback = true,
            userQuery = userQuery,
            onProgress = onProgress,
        )
    }

    private suspend fun executeToolCallingCycle(
        model: GenerativeModel,
        modelName: String,
        usedFallback: Boolean,
        userQuery: String,
        onProgress: (ToolExecutionTrace) -> Unit,
    ): ToolExecutionTrace {
        var trace = ToolExecutionTrace(
            modelUsed = modelName,
            userQuery = userQuery,
            usedFallbackModel = usedFallback,
        )
        onProgress(trace)

        val chat = model.startChat()
        var response = chat.sendMessage(userQuery)

        var toolTurns = 0
        val maxToolTurns = 4
        while (response.functionCalls.isNotEmpty() && toolTurns < maxToolTurns) {
            toolTurns++
            val responseParts = response.functionCalls.map { call: FunctionCallPart ->
                when (call.name) {
                    "lookup_order_status" -> {
                        val orderIdArg = call.args["order_id"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty()
                        trace = trace.copy(
                            toolRequested = call.name,
                            argumentsJson = """{"order_id": "$orderIdArg"}""",
                        )
                        onProgress(trace)

                        val lookupResult = OrderRepository.lookupOrderStatus(orderIdArg)
                        trace = trace.copy(lookupResult = lookupResult)
                        onProgress(trace)

                        FunctionResponsePart(
                            name = call.name,
                            response = lookupResult.toJsonObject(),
                        )
                    }

                    "lookup_customer" -> {
                        val emailArg = call.args["email"]?.jsonPrimitive?.contentOrNull?.trim().orEmpty()
                        trace = trace.copy(
                            toolRequested = call.name,
                            argumentsJson = """{"email": "$emailArg"}""",
                        )
                        onProgress(trace)

                        val customerJson = OrderRepository.lookupCustomer(emailArg)
                        FunctionResponsePart(
                            name = call.name,
                            response = customerJson,
                        )
                    }

                    else -> throw IllegalStateException("Unknown tool requested by Gemini: ${call.name}")
                }
            }

            response = chat.sendMessage(
                content(role = "user") {
                    responseParts.forEach { part(it) }
                }
            )
        }

        val finalText = response.text?.trim().orEmpty()
        if (finalText.isEmpty()) {
            throw IllegalStateException("Gemini returned an empty final response.")
        }

        val completedTrace = trace.copy(finalResponse = finalText)
        onProgress(completedTrace)
        return completedTrace
    }
}
