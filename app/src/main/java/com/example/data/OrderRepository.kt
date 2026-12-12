package com.example.data

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

data class CustomerOrder(
    val orderId: String,
    val customerName: String,
    val product: String,
    val status: String,
    val estimatedDelivery: String,
)

data class OrderLookupResult(
    val found: Boolean,
    val orderId: String,
    val order: CustomerOrder? = null,
    val message: String? = null,
) {
    fun toJsonObject(): JsonObject = buildJsonObject {
        put("found", found)
        put("order_id", orderId)
        if (found && order != null) {
            put("customer_name", order.customerName)
            put("product", order.product)
            put("status", order.status)
            put("estimated_delivery", order.estimatedDelivery)
        } else {
            put("message", message ?: "Order not found")
        }
    }

    fun toPrettyJson(): String = if (found && order != null) {
        """
        |{
        |  "found": true,
        |  "order_id": "${order.orderId}",
        |  "customer_name": "${order.customerName}",
        |  "product": "${order.product}",
        |  "status": "${order.status}",
        |  "estimated_delivery": "${order.estimatedDelivery}"
        |}
        """.trimMargin()
    } else {
        """
        |{
        |  "found": false,
        |  "order_id": "$orderId",
        |  "message": "${message ?: "Order not found"}"
        |}
        """.trimMargin()
    }
}

object OrderRepository {
    val orders: List<CustomerOrder> = listOf(
        CustomerOrder(
            orderId = "A123",
            customerName = "Maya Lin",
            product = "Noise-Canceling Wireless Headphones",
            status = "Shipped",
            estimatedDelivery = "2026-12-15",
        ),
        CustomerOrder(
            orderId = "B456",
            customerName = "Jordan Patel",
            product = "Ergonomic Mechanical Keyboard",
            status = "Processing",
            estimatedDelivery = "2026-12-18",
        ),
        CustomerOrder(
            orderId = "C789",
            customerName = "Elena Alvarez",
            product = "4K USB-C Travel Monitor",
            status = "Delivered",
            estimatedDelivery = "2026-12-08",
        ),
        CustomerOrder(
            orderId = "D012",
            customerName = "Marcus Vance",
            product = "Smart Desk Lamp Pro",
            status = "Cancelled",
            estimatedDelivery = "N/A",
        ),
        CustomerOrder(
            orderId = "E345",
            customerName = "Priya Nair",
            product = "Aluminum Laptop Stand",
            status = "Shipped",
            estimatedDelivery = "2026-12-14",
        ),
        CustomerOrder(
            orderId = "F678",
            customerName = "Noah Brooks",
            product = "100W GaN Fast Charger",
            status = "Processing",
            estimatedDelivery = "2026-12-20",
        ),
    )

    private val orderMap: Map<String, CustomerOrder> = orders.associateBy { it.orderId }
    private val validOrderIdRegex = Regex("^[A-Za-z0-9_-]{2,20}$")
    private val validEmailRegex = Regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$")

    private val customerEmailsByOrder: Map<String, String> = mapOf(
        "A123" to "maya.lin@example.com",
        "B456" to "jordan.patel@example.com",
        "C789" to "elena.alvarez@example.com",
        "D012" to "marcus.vance@example.com",
        "E345" to "priya.nair@example.com",
        "F678" to "noah.brooks@example.com",
    )

    val allowedTools: Set<String> = setOf("lookup_order_status", "lookup_customer")

    fun lookupOrderStatus(orderId: String): OrderLookupResult {
        val normalizedId = orderId.trim().uppercase()
        if (normalizedId.isEmpty()) {
            return OrderLookupResult(
                found = false,
                orderId = "",
                message = "Invalid order ID: order_id cannot be empty.",
            )
        }
        if (!validOrderIdRegex.matches(normalizedId)) {
            return OrderLookupResult(
                found = false,
                orderId = normalizedId,
                message = "Invalid order ID format. Expected 2-20 alphanumeric characters (e.g., A123).",
            )
        }
        val order = orderMap[normalizedId]
        return if (order != null) {
            OrderLookupResult(
                found = true,
                orderId = normalizedId,
                order = order,
            )
        } else {
            OrderLookupResult(
                found = false,
                orderId = normalizedId,
                message = "Order not found",
            )
        }
    }

    fun lookupCustomer(email: String): JsonObject {
        val normalizedEmail = email.trim().lowercase()
        if (normalizedEmail.isEmpty() || !validEmailRegex.matches(normalizedEmail)) {
            return buildJsonObject {
                put("found", false)
                put("email", normalizedEmail)
                put("message", "Invalid email format.")
            }
        }
        val matchingOrders = orders.filter {
            customerEmailsByOrder[it.orderId] == normalizedEmail
        }
        if (matchingOrders.isEmpty()) {
            return buildJsonObject {
                put("found", false)
                put("email", normalizedEmail)
                put("message", "Customer not found")
            }
        }
        val first = matchingOrders.first()
        return buildJsonObject {
            put("found", true)
            put("email", normalizedEmail)
            put("customer_name", first.customerName)
            put("order_ids", matchingOrders.joinToString(",") { it.orderId })
        }
    }
}
