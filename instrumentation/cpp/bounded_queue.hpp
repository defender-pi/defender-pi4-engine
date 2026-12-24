#ifndef DEFENDER_BOUNDING_QUEUE_HPP
#define DEFENDER_BOUNDING_QUEUE_HPP

#include <atomic>
#include <cstddef>
#include <vector>

namespace defender_profiler {

template <typename T>
class BoundedQueue {
public:
    explicit BoundedQueue(std::size_t capacity)
        : capacity_(capacity), slots_(capacity + 1), head_(0), tail_(0)
    {
        if (capacity == 0)
            capacity_ = 1;
    }

    bool try_push(const T& value)
    {
        const std::size_t tail = tail_.load(std::memory_order_acquire);
        const std::size_t next = (tail + 1) % slots_.size();
        if (next == head_.load(std::memory_order_acquire))
            return false;

        slots_[tail] = value;
        tail_.store(next, std::memory_order_release);
        return true;
    }

    bool try_pop(T& value)
    {
        const std::size_t head = head_.load(std::memory_order_acquire);
        if (head == tail_.load(std::memory_order_acquire))
            return false;

        value = slots_[head];
        head_.store((head + 1) % slots_.size(), std::memory_order_release);
        return true;
    }

    bool empty() const
    {
        return head_.load(std::memory_order_acquire)
               == tail_.load(std::memory_order_acquire);
    }

    std::size_t size() const
    {
        const std::size_t head = head_.load(std::memory_order_acquire);
        const std::size_t tail = tail_.load(std::memory_order_acquire);
        if (tail >= head)
            return tail - head;
        return slots_.size() - head + tail;
    }

    std::size_t capacity() const
    {
        return capacity_;
    }

private:
    std::size_t capacity_;
    std::vector<T> slots_;
    std::atomic<std::size_t> head_;
    std::atomic<std::size_t> tail_;
};

} // namespace defender_profiler

#endif // DEFENDER_BOUNDING_QUEUE_HPP
