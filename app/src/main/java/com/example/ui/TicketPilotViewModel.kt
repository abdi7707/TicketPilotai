package com.example.ui

import android.util.Log
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.ai.TicketPilotAgent
import com.example.ai.ToolExecutionTrace
import com.example.data.CustomerOrder
import com.example.data.OrderRepository
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

private const val TAG = "TicketPilotViewModel"

sealed interface AgentUiState {
    data object Idle : AgentUiState
    data class Running(val trace: ToolExecutionTrace) : AgentUiState
    data class Success(val trace: ToolExecutionTrace) : AgentUiState
    data class Error(
        val message: String,
        val partialTrace: ToolExecutionTrace? = null,
    ) : AgentUiState
}

class TicketPilotViewModel(
    private val agent: TicketPilotAgent = TicketPilotAgent(),
) : ViewModel() {

    private val _queryInput = MutableStateFlow("")
    val queryInput: StateFlow<String> = _queryInput.asStateFlow()

    private val _uiState = MutableStateFlow<AgentUiState>(AgentUiState.Idle)
    val uiState: StateFlow<AgentUiState> = _uiState.asStateFlow()

    val availableOrders: List<CustomerOrder> = OrderRepository.orders

    fun onQueryChanged(newValue: String) {
        _queryInput.value = newValue
    }

    fun submitQuickPrompt(prompt: String) {
        _queryInput.value = prompt
        submitQuery(prompt)
    }

    fun submitQuery(explicitQuery: String? = null) {
        val query = (explicitQuery ?: _queryInput.value).trim()
        if (query.isEmpty()) {
            _uiState.value = AgentUiState.Error("Enter an order question first (e.g., What's the status of order A123?).")
            return
        }

        var latestTrace: ToolExecutionTrace? = null
        _uiState.value = AgentUiState.Running(
            ToolExecutionTrace(
                modelUsed = "gemini-4-hydrogen",
                userQuery = query,
            )
        )

        viewModelScope.launch {
            try {
                val result = agent.askOrderQuestion(query) { trace ->
                    latestTrace = trace
                    _uiState.value = AgentUiState.Running(trace)
                }
                _uiState.value = AgentUiState.Success(result)
            } catch (e: TimeoutCancellationException) {
                Log.e(TAG, "TicketPilot request timed out", e)
                _uiState.value = AgentUiState.Error(
                    message = "Gemini request timed out. Please try again.",
                    partialTrace = latestTrace,
                )
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e(TAG, "TicketPilot request failed", e)
                _uiState.value = AgentUiState.Error(
                    message = e.localizedMessage ?: "Failed to query Gemini.",
                    partialTrace = latestTrace,
                )
            }
        }
    }

    fun clearTrace() {
        _queryInput.value = ""
        _uiState.value = AgentUiState.Idle
    }
}
