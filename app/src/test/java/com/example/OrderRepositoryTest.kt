package com.example

import com.example.data.OrderRepository
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OrderRepositoryTest {
    @Test
    fun repositoryContainsSixOrders() {
        assertEquals(6, OrderRepository.orders.size)
    }

    @Test
    fun lookupA123ReturnsShippedOrder() {
        val result = OrderRepository.lookupOrderStatus("a123")
        assertTrue(result.found)
        assertEquals("A123", result.orderId)
        assertEquals("Shipped", result.order?.status)
        assertEquals("2026-12-15", result.order?.estimatedDelivery)
    }

    @Test
    fun lookupUnknownReturnsNotFound() {
        val result = OrderRepository.lookupOrderStatus("Z999")
        assertFalse(result.found)
        assertEquals("Order not found", result.message)
    }

    @Test
    fun lookupEmptyOrInvalidIsHandledSafely() {
        val emptyResult = OrderRepository.lookupOrderStatus("   ")
        assertFalse(emptyResult.found)
        assertTrue(emptyResult.message?.contains("Invalid") == true)
    }

    @Test
    fun lookupCustomerReturnsMatchingOrderIds() {
        val result = OrderRepository.lookupCustomer("maya.lin@example.com")
        assertEquals("true", result["found"].toString())
        assertTrue(result["order_ids"].toString().contains("A123"))
    }
}
