import React from 'react';

export const HandCard = ({ children, className = "", ...props }: React.HTMLAttributes<HTMLDivElement>) => (
  <div className={`hand-card ${className}`} {...props}>
    {children}
  </div>
);

export const HandButton = ({ children, className = "", variant = "default", ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "default" | "primary" | "accent" }) => {
  const variantClass = variant === "primary" ? "hand-button-primary" : variant === "accent" ? "hand-button-accent" : "";
  return (
    <button className={`hand-button ${variantClass} ${className}`} {...props}>
      {children}
    </button>
  );
};

export const HandInput = ({ className = "", ...props }: React.InputHTMLAttributes<HTMLInputElement>) => (
  <input className={`hand-input ${className}`} {...props} />
);
