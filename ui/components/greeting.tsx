import { motion } from "framer-motion";

export const Greeting = () => {
  return (
    <div
      className="mx-auto mt-8 flex size-full max-w-3xl flex-col justify-center px-4 md:mt-20 md:px-8"
      key="overview"
    >
      {/* Robot Icon */}
      <motion.div
        animate={{ opacity: 1, scale: 1 }}
        className="mx-auto mb-6"
        exit={{ opacity: 0, scale: 0.8 }}
        initial={{ opacity: 0, scale: 0.8 }}
        transition={{ delay: 0.3 }}
      >
        <div className="bg-zinc-900 dark:bg-white p-5 rounded-2xl inline-block">
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="40"
            height="40"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="text-white dark:text-zinc-900"
          >
            <rect width="18" height="10" x="3" y="11" rx="2" />
            <circle cx="12" cy="5" r="2" />
            <path d="M12 7v4" />
            <line x1="8" x2="8" y1="16" y2="16" />
            <line x1="16" x2="16" y1="16" y2="16" />
          </svg>
        </div>
      </motion.div>

      {/* Title */}
      <motion.div
        animate={{ opacity: 1, y: 0 }}
        className="text-center font-bold text-2xl md:text-3xl text-zinc-900 dark:text-white"
        exit={{ opacity: 0, y: 10 }}
        initial={{ opacity: 0, y: 10 }}
        transition={{ delay: 0.4 }}
      >
        Agentic Ecommerce Chatbot
      </motion.div>

      {/* Subtitle */}
      <motion.div
        animate={{ opacity: 1, y: 0 }}
        className="text-center text-lg text-zinc-500 dark:text-zinc-400 mt-2"
        exit={{ opacity: 0, y: 10 }}
        initial={{ opacity: 0, y: 10 }}
        transition={{ delay: 0.5 }}
      >
        Trợ lý AI thông minh cho sản phẩm điện tử
      </motion.div>

      {/* Divider */}
      <motion.div
        animate={{ opacity: 1, scaleX: 1 }}
        className="w-24 h-0.5 bg-zinc-200 dark:bg-zinc-700 mx-auto mt-6 mb-6"
        exit={{ opacity: 0, scaleX: 0 }}
        initial={{ opacity: 0, scaleX: 0 }}
        transition={{ delay: 0.6 }}
      />

      {/* Question */}
      <motion.div
        animate={{ opacity: 1, y: 0 }}
        className="text-center text-zinc-600 dark:text-zinc-300 text-base md:text-lg"
        exit={{ opacity: 0, y: 10 }}
        initial={{ opacity: 0, y: 10 }}
        transition={{ delay: 0.7 }}
      >
        Tôi có thể giúp gì cho bạn hôm nay?
      </motion.div>

      {/* Features */}
      <motion.div
        animate={{ opacity: 1, y: 0 }}
        className="flex flex-wrap items-center justify-center gap-4 mt-8"
        exit={{ opacity: 0, y: 10 }}
        initial={{ opacity: 0, y: 10 }}
        transition={{ delay: 0.8 }}
      >
        <div className="flex items-center gap-2 text-sm text-zinc-500 dark:text-zinc-400">
          <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="m9 12 2 2 4-4" />
            <circle cx="12" cy="12" r="10" />
          </svg>
          Tư vấn sản phẩm
        </div>
        <div className="flex items-center gap-2 text-sm text-zinc-500 dark:text-zinc-400">
          <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="m9 12 2 2 4-4" />
            <circle cx="12" cy="12" r="10" />
          </svg>
          So sánh giá
        </div>
        <div className="flex items-center gap-2 text-sm text-zinc-500 dark:text-zinc-400">
          <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="m9 12 2 2 4-4" />
            <circle cx="12" cy="12" r="10" />
          </svg>
          Tìm kiếm thông minh
        </div>
      </motion.div>
    </div>
  );
};
